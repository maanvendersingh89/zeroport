#!/usr/bin/env python3
"""Cross-platform (macOS + Windows) core for Caddy + Cloudflare Tunnel management.
Runs strictly in user space — no admin/sudo/UAC permissions required.
"""

import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import socket
import plistlib
import ssl
import subprocess
import tarfile
import threading
import time
from typing import Callable
from urllib.parse import urlparse
import urllib.error
import urllib.request
import zipfile

SYSTEM = platform.system()  # "Darwin", "Windows", "Linux"
IS_WIN = SYSTEM == "Windows"
IS_MAC = SYSTEM == "Darwin"

HOME = Path.home()
SITES_DIR = HOME / "Sites"
CADDYFILE = SITES_DIR / "Caddyfile"
LOGS_DIR = SITES_DIR / "logs"
CF_DIR = HOME / ".cloudflared"
CF_CONFIG = CF_DIR / "config.yml"
CF_CERT = CF_DIR / "cert.pem"
APP_STATE_FILE = SITES_DIR / ".hostmanager_state.json"
PID_FILE = SITES_DIR / ".zeroport_pids.json"

HOSTNAME_RE = re.compile(r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?\.)+[a-zA-Z]{2,}$")

# Track child processes on Windows (or non-launchd)
_PROCS: dict[str, subprocess.Popen] = {}


def get_bin_dir() -> Path:
    if IS_WIN:
        base = Path(os.environ.get("LOCALAPPDATA", HOME / "AppData" / "Local"))
        return base / "HostManager" / "bin"
    return HOME / ".local" / "bin"


def exe_name(name: str) -> str:
    return f"{name}.exe" if IS_WIN else name


def get_arch() -> str:
    m = platform.machine().lower()
    if m in ("arm64", "aarch64"):
        return "arm64"
    return "amd64"


def _popen_kwargs() -> dict:
    if IS_WIN:
        return {"creationflags": subprocess.CREATE_NO_WINDOW}
    return {}


def run_cmd(args: list[str], timeout: int = 20) -> tuple[int, str, str]:
    proc = subprocess.run(
        args,
        capture_output=True,
        text=True,
        timeout=timeout,
        **_popen_kwargs(),
    )
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def find_binary(name: str) -> str | None:
    fname = exe_name(name)
    candidates = [get_bin_dir() / fname]
    if IS_MAC:
        candidates.extend([Path("/opt/homebrew/bin") / fname, Path("/usr/local/bin") / fname])
    for c in candidates:
        if c.exists() and (IS_WIN or os.access(c, os.X_OK)):
            return str(c)
    return shutil.which(fname)


def format_size(num_bytes: int | None) -> str:
    if num_bytes is None or num_bytes < 0:
        return "unknown"
    if num_bytes < 1024:
        return f"{num_bytes} B"
    if num_bytes < 1024 * 1024:
        return f"{num_bytes / 1024:.1f} KB"
    return f"{num_bytes / (1024 * 1024):.1f} MB"


def binary_info(name: str) -> dict:
    path = find_binary(name)
    if not path:
        return {"installed": False, "path": None, "version": None, "size_bytes": None, "size": None}
    flag = "version" if name == "caddy" else "--version"
    try:
        code, out, _ = run_cmd([path, flag], timeout=5)
        version = out.splitlines()[0] if code == 0 and out else "installed"
    except Exception:
        version = "installed"
    try:
        size_bytes = Path(path).stat().st_size
    except Exception:
        size_bytes = None
    return {
        "installed": True,
        "path": path,
        "version": version,
        "size_bytes": size_bytes,
        "size": format_size(size_bytes) if size_bytes is not None else None,
    }


def ensure_dirs() -> None:
    SITES_DIR.mkdir(parents=True, exist_ok=True)
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    CF_DIR.mkdir(parents=True, exist_ok=True)
    get_bin_dir().mkdir(parents=True, exist_ok=True)


def ensure_mac_launch_agent(name: str, bin_path: str) -> None:
    if not IS_MAC:
        return
    plist_dir = HOME / "Library" / "LaunchAgents"
    plist_dir.mkdir(parents=True, exist_ok=True)
    plist_path = plist_dir / f"com.local.{name}.plist"
    if plist_path.exists():
        return
    args = (
        [bin_path, "run", "--config", str(CADDYFILE), "--adapter", "caddyfile"]
        if name == "caddy"
        else [bin_path, "tunnel", "--config", str(CF_CONFIG), "run"]
    )
    # plistlib escapes paths containing XML characters correctly.
    with plist_path.open("wb") as f:
        plistlib.dump({
            "Label": f"com.local.{name}", "ProgramArguments": args,
            "RunAtLoad": True, "KeepAlive": True,
            "StandardOutPath": str(LOGS_DIR / f"{name}.out.log"),
            "StandardErrorPath": str(LOGS_DIR / f"{name}.err.log"),
        }, f)


def normalize_pkg_name(name: str) -> str:
    n = name.strip().lower()
    if n == "cloudflare":
        return "cloudflared"
    return n


def _load_app_state() -> dict:
    if not APP_STATE_FILE.exists():
        return {"skipped_auto_install": []}
    try:
        data = json.loads(APP_STATE_FILE.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"skipped_auto_install": []}


def _save_app_state(data: dict) -> None:
    SITES_DIR.mkdir(parents=True, exist_ok=True)
    APP_STATE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def is_auto_install_skipped(name: str) -> bool:
    name = normalize_pkg_name(name)
    state = _load_app_state()
    return name in state.get("skipped_auto_install", [])


def set_auto_install_skipped(name: str, skip: bool) -> None:
    name = normalize_pkg_name(name)
    state = _load_app_state()
    skipped = set(state.get("skipped_auto_install", []))
    if skip:
        skipped.add(name)
    else:
        skipped.discard(name)
    state["skipped_auto_install"] = sorted(skipped)
    _save_app_state(state)


def _ssl_context() -> ssl.SSLContext:
    for ca_path in (
        "/etc/ssl/cert.pem",
        "/private/etc/ssl/cert.pem",
        "/opt/homebrew/etc/ca-certificates/cert.pem",
        "/usr/local/etc/ca-certificates/cert.pem",
    ):
        if Path(ca_path).exists():
            return ssl.create_default_context(cafile=ca_path)
    try:
        import certifi  # type: ignore

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _probe_content_length(url: str, ctx: ssl.SSLContext) -> int | None:
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "HostManager/1.0"})
        with urllib.request.urlopen(req, context=ctx, timeout=10) as resp:
            hdr = resp.headers.get("Content-Length")
            return int(hdr) if hdr and hdr.isdigit() else None
    except Exception:
        return None


class DownloadCancelledError(Exception):
    pass


def _download_file(
    url: str,
    dest: Path,
    label: str = "file",
    progress_cb: Callable[[float | None, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> None:
    try:
        ctx = _ssl_context()
        req = urllib.request.Request(url, headers={"User-Agent": "HostManager/1.0"})
        with urllib.request.urlopen(req, context=ctx, timeout=120) as resp, open(dest, "wb") as out_f:
            total_hdr = resp.headers.get("Content-Length")
            total = int(total_hdr) if total_hdr and total_hdr.isdigit() else _probe_content_length(url, ctx)
            downloaded = 0
            last_emit = 0.0
            while True:
                if cancel_event and cancel_event.is_set():
                    raise DownloadCancelledError(f"Stopped {label} download")
                chunk = resp.read(65536)
                if not chunk:
                    break
                out_f.write(chunk)
                downloaded += len(chunk)
                now = time.monotonic()
                if progress_cb and (now - last_emit >= 0.08 or (total and downloaded >= total)):
                    last_emit = now
                    if total and total > 0:
                        pct = min(100.0, (downloaded / total) * 100.0)
                        progress_cb(pct, f"Downloading {label}: {pct:.0f}% ({format_size(downloaded)} / Total: {format_size(total)})")
                    else:
                        progress_cb(None, f"Downloading {label}: {format_size(downloaded)} (Total: unknown)")
            if progress_cb:
                final_total = total if (total and total > 0) else downloaded
                progress_cb(100.0, f"Downloaded {label} (Total: {format_size(final_total)})")
        return
    except DownloadCancelledError:
        dest.unlink(missing_ok=True)
        raise
    except Exception as exc:
        dest.unlink(missing_ok=True)
        if "CERTIFICATE_VERIFY_FAILED" not in str(exc):
            raise
    if progress_cb:
        progress_cb(None, f"Downloading {label} via curl...")
    curl_bin = shutil.which("curl")
    if not curl_bin:
        raise RuntimeError(f"SSL certificate verification failed and curl is unavailable for {url}")
    proc = subprocess.Popen(
        [curl_bin, "-fsSL", "-o", str(dest), url],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        **_popen_kwargs(),
    )
    while proc.poll() is None:
        if cancel_event and cancel_event.is_set():
            proc.terminate()
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()
            dest.unlink(missing_ok=True)
            raise DownloadCancelledError(f"Stopped {label} download")
        time.sleep(0.1)
    _, err = proc.communicate()
    if proc.returncode != 0:
        dest.unlink(missing_ok=True)
        raise RuntimeError((err or "").strip() or f"curl failed with exit code {proc.returncode}")


def release_asset(repo: str, pattern: str) -> tuple[str, str]:
    """Return (download URL, SHA-256) for an asset of the latest GitHub release."""
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/latest",
        headers={"User-Agent": "HostManager/1.0", "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req, context=_ssl_context(), timeout=30) as resp:
        release = json.load(resp)
    for asset in release.get("assets", []):
        if re.fullmatch(pattern, asset.get("name", "")):
            digest = asset.get("digest") or ""
            if not digest.startswith("sha256:"):
                raise RuntimeError(f"No SHA-256 digest published for {asset['name']}; not installing")
            return asset["browser_download_url"], digest[len("sha256:"):]
    raise RuntimeError(f"No download found in {repo} for this computer")


def verify_sha256(path: Path, expected: str) -> None:
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest().lower() != expected.lower():
        path.unlink(missing_ok=True)
        raise RuntimeError("Checksum mismatch: the download is damaged or was altered")


def _extract_member(archive: Path, member: str, dest: Path) -> None:
    """Copy one expected regular file out of a zip or tar.gz; never extract paths."""
    limit = 512 * 1024 * 1024
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as zf:
            info = zf.getinfo(member)
            if info.file_size > limit:
                raise RuntimeError("Invalid archive")
            with zf.open(info) as src, dest.open("wb") as dst:
                shutil.copyfileobj(src, dst)
        return
    with tarfile.open(archive, "r:gz") as tf:
        found = [m for m in tf.getmembers() if m.name in (member, f"./{member}") and m.isfile()]
        if len(found) != 1 or found[0].size > limit:
            raise RuntimeError("Invalid archive")
        with tf.extractfile(found[0]) as src, dest.open("wb") as dst:
            shutil.copyfileobj(src, dst)


def install_binary(
    name: str,
    log_cb: Callable[[str], None] | None = None,
    progress_cb: Callable[[float | None, str], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> tuple[bool, str]:
    name = normalize_pkg_name(name)
    if name not in ("caddy", "cloudflared"):
        return False, "Unsupported binary"
    ensure_dirs()
    arch = get_arch()
    os_slug = "windows" if IS_WIN else "darwin"
    bin_dir = get_bin_dir()
    target = bin_dir / exe_name(name)

    def emit(pct: float | None, msg: str) -> None:
        if log_cb:
            log_cb(msg)
        if progress_cb:
            progress_cb(pct, msg)

    download = None
    tmp = bin_dir / f"{exe_name(name)}.tmp"
    try:
        emit(0.0, f"Looking up the latest {name} release...")
        if name == "caddy":
            ext = "zip" if IS_WIN else r"tar\.gz"
            caddy_os = "windows" if IS_WIN else "mac"
            url, sha = release_asset("caddyserver/caddy", rf"caddy_[0-9.]+_{caddy_os}_{arch}\.{ext}")
        else:
            # cloudflared publishes no Windows ARM build; Windows on ARM runs the x64 one.
            asset = "cloudflared-windows-amd64.exe" if IS_WIN else f"cloudflared-darwin-{arch}.tgz"
            url, sha = release_asset("cloudflare/cloudflared", re.escape(asset))
        download = bin_dir / f"download-{url.rsplit('/', 1)[-1]}"
        emit(0.0, f"Downloading {name} ({os_slug}/{arch})...")
        _download_file(url, download, label=name, progress_cb=emit, cancel_event=cancel_event)
        emit(100.0, f"Verifying {name}...")
        verify_sha256(download, sha)
        emit(100.0, f"Installing {name}...")
        if download.name.endswith(".exe"):
            download.replace(tmp)
        else:
            _extract_member(download, exe_name(name), tmp)
        if not IS_WIN:
            tmp.chmod(0o755)
        tmp.replace(target)
        if name == "caddy" and not CADDYFILE.exists():
            write_caddyfile({})
    except DownloadCancelledError:
        return False, f"Stopped {name} installation"
    except Exception as exc:
        return False, f"Failed to install {name}: {exc}"
    finally:
        if download:
            download.unlink(missing_ok=True)
        tmp.unlink(missing_ok=True)

    emit(100.0, f"Configuring {name} service...")
    ensure_mac_launch_agent(name, str(target))
    set_auto_install_skipped(name, False)
    info = binary_info(name)
    return info["installed"], info.get("version") or "Installed"


def remove_binary(name: str, log_cb: Callable[[str], None] | None = None) -> tuple[bool, str]:
    name = normalize_pkg_name(name)
    if name not in ("caddy", "cloudflared"):
        return False, "Unsupported binary"

    if log_cb:
        log_cb(f"Stopping {name} service...")
    service_action(name, "stop")

    if IS_MAC:
        plist = HOME / "Library" / "LaunchAgents" / f"com.local.{name}.plist"
        if plist.exists():
            run_cmd(["launchctl", "unload", str(plist)])
            plist.unlink(missing_ok=True)

    target = get_bin_dir() / exe_name(name)
    removed_local = False
    if target.exists():
        if log_cb:
            log_cb(f"Removing {target}...")
        target.unlink()
        removed_local = True

    set_auto_install_skipped(name, True)
    remaining = find_binary(name)
    if removed_local and not remaining:
        return True, f"Removed {name} ({target})"
    if removed_local and remaining:
        return True, f"Removed {target}. External {name} still exists at {remaining}."
    if remaining:
        return False, f"{name} is managed externally at {remaining}; remove it with your package manager."
    return False, f"{name} is not installed"


def get_pkg_commands() -> list[dict]:
    """Return CLI and terminal commands for installing and removing Caddy and Cloudflared."""
    if IS_WIN:
        return [
            {
                "title": "App CLI Commands",
                "items": [
                    ("Install Both", "python app.py install all"),
                    ("Remove Both", "python app.py remove all"),
                    ("Install Caddy", "python app.py install caddy"),
                    ("Install Cloudflared", "python app.py install cloudflare"),
                    ("Remove Caddy", "python app.py remove caddy"),
                    ("Remove Cloudflared", "python app.py remove cloudflare"),
                ],
            },
            {
                "title": "Windows Terminal Commands (auto-installs Python if missing)",
                "items": [
                    ("Full App Install", "install.bat"),
                    ("Install Both (winget)", "where python >nul 2>&1 || winget install -e --id Python.Python.3.12 && winget install -e --id CaddyServer.Caddy && winget install -e --id Cloudflare.cloudflared"),
                    ("Remove Both (winget)", "winget uninstall CaddyServer.Caddy && winget uninstall Cloudflare.cloudflared"),
                ],
            },
        ]
    return [
        {
            "title": "App CLI Commands",
            "items": [
                ("Install Both", "python3 app.py install all"),
                ("Remove Both", "python3 app.py remove all"),
                ("Install Caddy", "python3 app.py install caddy"),
                ("Install Cloudflared", "python3 app.py install cloudflare"),
                ("Remove Caddy", "python3 app.py remove caddy"),
                ("Remove Cloudflared", "python3 app.py remove cloudflare"),
            ],
        },
        {
            "title": "macOS Terminal Commands (auto-installs brew & python3 if missing)",
            "items": [
                ("Full App Install", "./install.sh"),
                ("Install All (brew)", 'command -v brew >/dev/null 2>&1 || NONINTERACTIVE=1 /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"; command -v python3 >/dev/null 2>&1 || brew install python python-tk; brew install caddy cloudflared'),
                ("Remove Both (brew)", "brew uninstall caddy cloudflared"),
            ],
        },
    ]


def _load_pids() -> dict:
    try:
        data = json.loads(PID_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_pid(name: str, pid: int | None) -> None:
    pids = _load_pids()
    if pid is None:
        pids.pop(name, None)
    else:
        pids[name] = pid
    _write_text(PID_FILE, json.dumps(pids))


def _pid_runs(pid: int, name: str) -> bool:
    """True only if pid is alive and is this program (PIDs get reused)."""
    try:
        if IS_WIN:
            code, out, _ = run_cmd(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"], timeout=10)
            return code == 0 and out.lower().startswith(f'"{exe_name(name)}"')
        code, out, _ = run_cmd(["ps", "-p", str(pid), "-o", "stat=,comm="], timeout=10)
        parts = out.split(None, 1)
        return code == 0 and len(parts) == 2 and not parts[0].startswith("Z") and Path(parts[1]).name == name
    except (OSError, subprocess.SubprocessError):
        return False


def service_status(name: str) -> dict:
    if IS_MAC:
        uid = str(os.getuid())
        label = f"com.local.{name}"
        code, out, _ = run_cmd(["launchctl", "print", f"gui/{uid}/{label}"])
        running = code == 0 and "state = running" in out
        pid_m = re.search(r"pid = (\d+)", out)
        return {"running": running, "pid": int(pid_m.group(1)) if pid_m else None}
    proc = _PROCS.get(name)
    if proc and proc.poll() is None:
        return {"running": True, "pid": proc.pid}
    pid = _load_pids().get(name)
    if isinstance(pid, int) and _pid_runs(pid, name):
        return {"running": True, "pid": pid}
    return {"running": False, "pid": None}


def _stop_process(name: str) -> bool:
    status = service_status(name)
    if status["running"]:
        proc = _PROCS.get(name)
        if proc and proc.pid == status["pid"]:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        else:
            if IS_WIN:
                run_cmd(["taskkill", "/PID", str(status["pid"]), "/F"])
            else:
                os.kill(status["pid"], signal.SIGTERM)
            for _ in range(50):
                if not _pid_runs(status["pid"], name):
                    break
                time.sleep(0.1)
            else:
                return False
    _PROCS.pop(name, None)
    _save_pid(name, None)
    return True


def service_action(name: str, action: str) -> tuple[bool, str]:
    bin_path = find_binary(name)
    if not bin_path:
        return False, f"{name} is not installed"
    ensure_dirs()

    if IS_MAC:
        uid = str(os.getuid())
        plist = HOME / "Library" / "LaunchAgents" / f"com.local.{name}.plist"
        ensure_mac_launch_agent(name, bin_path)
        target = f"gui/{uid}/com.local.{name}"
        if action == "restart":
            code, out, err = run_cmd(["launchctl", "kickstart", "-k", target])
            if code != 0:
                run_cmd(["launchctl", "load", "-w", str(plist)])
                code, out, err = run_cmd(["launchctl", "kickstart", "-k", target])
            return code == 0, err or out or "Restarted"
        if action == "start":
            code, out, err = run_cmd(["launchctl", "load", "-w", str(plist)])
            return code == 0, err or out or "Started"
        if action == "stop":
            code, out, err = run_cmd(["launchctl", "unload", str(plist)])
            return code == 0, err or out or "Stopped"
        return False, "Invalid action"

    # Windows / generic user-space process management (no admin needed)
    if action in ("stop", "restart"):
        if not _stop_process(name):
            return False, f"Could not stop {name}"
        if action == "stop":
            return True, "Stopped"

    if action in ("start", "restart"):
        if service_status(name)["running"]:
            return True, "Already running"
        if name == "caddy" and not CADDYFILE.exists():
            write_caddyfile({})
        if name == "cloudflared" and not CF_CONFIG.exists():
            return False, "Cloudflare config.yml not created yet"
        args = (
            [bin_path, "run", "--config", str(CADDYFILE), "--adapter", "caddyfile"]
            if name == "caddy"
            else [bin_path, "tunnel", "--config", str(CF_CONFIG), "run"]
        )
        out_f = open(LOGS_DIR / f"{name}.out.log", "a", encoding="utf-8")
        err_f = open(LOGS_DIR / f"{name}.err.log", "a", encoding="utf-8")
        try:
            _PROCS[name] = subprocess.Popen(
                args, stdout=out_f, stderr=err_f, **_popen_kwargs()
            )
        finally:
            out_f.close()
            err_f.close()
        _save_pid(name, _PROCS[name].pid)
        return True, f"Started (PID {_PROCS[name].pid})"
    return False, "Invalid action"


def _write_text(path: Path, text: str) -> None:
    """Replace a file atomically, keeping the previous version as <name>.bak."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path != PID_FILE:
        shutil.copy2(path, path.with_name(path.name + ".bak"))
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _caddy_blocks(text: str) -> list[tuple[int, int, int, str]]:
    """Top-level ':port { ... }' blocks as (start, end, port, body)."""
    blocks = []
    depth, start, port, body_start, offset = 0, 0, None, 0, 0
    for line in text.splitlines(keepends=True):
        code = re.sub(r'`[^`]*`|"(?:\\.|[^"\\])*"', '""', line)
        code = re.sub(r"(^|\s)#.*", "", code)
        if depth == 0:
            head = re.match(r"\s*(?:http://)?:(\d+)\s*\{\s*$", code)
            if head:
                start, port, body_start = offset, int(head.group(1)), offset + len(line)
        depth += len(re.findall(r"(?<!\S)\{(?!\S)", code)) - len(re.findall(r"(?<!\S)\}(?!\S)", code))
        if depth == 0 and port is not None:
            blocks.append((start, offset + len(line), port, text[body_start:offset]))
            port = None
        offset += len(line)
    return blocks


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) > 1 and value[0] == value[-1] == "`":
        return value[1:-1]
    if len(value) > 1 and value[0] == value[-1] == '"':
        return value[1:-1].replace('\\"', '"')
    return value


def _quote(path: str) -> str:
    if "\n" in path or "\r" in path:
        raise ValueError("Folder path cannot contain line breaks")
    if "`" not in path:
        return f"`{path}`"
    return '"' + path.replace('"', '\\"') + '"'


def parse_caddyfile() -> dict[int, str]:
    if not CADDYFILE.exists():
        return {}
    blocks: dict[int, str] = {}
    for _, _, port, body in _caddy_blocks(CADDYFILE.read_text(encoding="utf-8")):
        root_m = re.search(r"^\s*root\s+\*\s+(.+)$", body, re.MULTILINE)
        if root_m:
            blocks[port] = _unquote(root_m.group(1))
    return blocks


def _site_block(port: int, root: str) -> str:
    return (f":{port} {{\n\tbind 127.0.0.1\n\troot * {_quote(root)}\n"
            "\tfile_server\n\tencode gzip\n}\n")


def write_caddyfile(port_roots: dict[int, str]) -> None:
    """Make the static sites match port_roots, leaving all other text as the user wrote it."""
    if CADDYFILE.exists():
        text = CADDYFILE.read_text(encoding="utf-8")
    else:
        text = "{\n\tauto_https off\n\tadmin off\n}\n"
    current = parse_caddyfile()
    for start, end, port, _ in reversed(_caddy_blocks(text)):
        if port not in current:
            continue  # not a static site of ours (for example a custom proxy)
        if port not in port_roots:
            text = text[:start] + text[end:].lstrip("\n")
        elif port_roots[port] != current[port] or re.search(
                r"root\s+\*\s+(?![`\"])\S+[ \t]+\S", text[start:end]):  # unquoted path with spaces
            line = f"root * {_quote(port_roots[port])}"
            block = re.sub(r"root\s+\*\s+.+", lambda _: line, text[start:end], count=1)
            text = text[:start] + block + text[end:]
    for port in sorted(set(port_roots) - set(current)):
        text = text.rstrip("\n") + "\n\n" + _site_block(port, port_roots[port])
    _write_text(CADDYFILE, text.rstrip("\n") + "\n")


def _split_cf_config(text: str) -> tuple[list[str], list[list[str]], list[str]]:
    """Split config.yml into (lines up to 'ingress:', one line list per rule, lines after)."""
    lines = text.splitlines()
    head_end = next((i for i, l in enumerate(lines) if re.match(r"ingress:\s*(\[\s*\])?\s*(#.*)?$", l)), None)
    if head_end is None:
        return lines, [], []
    head = lines[:head_end] + ["ingress:"]
    rules: list[list[str]] = []
    pending: list[str] = []
    indent = None
    i = head_end + 1
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        depth = len(line) - len(line.lstrip(" "))
        if not stripped or stripped.startswith("#"):
            pending.append(line)
        elif stripped.startswith("- ") and (indent is None or depth == indent):
            indent = depth
            rules.append(pending + [line])
            pending = []
        elif indent is not None and depth > indent:
            rules[-1].extend(pending + [line])
            pending = []
        else:
            break
        i += 1
    return head, rules, pending + lines[i:]


def _rule_fields(rule: list[str]) -> dict:
    """The rule's own keys; nested settings such as originRequest are ignored."""
    fields: dict = {}
    key_indent = None
    for line in rule:
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if key_indent is None:
            if not stripped.startswith("- "):
                continue
            key_indent = line.index("- ") + 2
            stripped = stripped[2:].strip()
        elif len(line) - len(line.lstrip(" ")) != key_indent:
            continue
        if ":" in stripped:
            key, value = stripped.split(":", 1)
            fields[key.strip()] = _unquote(value.strip().strip("'"))
    return fields


def parse_cf_config() -> dict:
    if not CF_CONFIG.exists():
        return {"tunnel": "", "credentials_file": "", "ingress": []}
    head, rules, tail = _split_cf_config(CF_CONFIG.read_text(encoding="utf-8"))
    top: dict[str, str] = {}
    for line in head + tail:
        m = re.match(r"(tunnel|credentials-file):\s*(.+?)\s*$", line)
        if m:
            top[m.group(1)] = m.group(2).strip("'\"")
    return {
        "tunnel": top.get("tunnel", ""),
        "credentials_file": top.get("credentials-file", ""),
        "ingress": [_rule_fields(r) for r in rules],
    }


def write_cf_config(tunnel: str, cred_file: str, routes: list[dict]) -> None:
    """Make the hostname rules match routes, keeping other settings and per-rule options."""
    text = CF_CONFIG.read_text(encoding="utf-8") if CF_CONFIG.exists() else ""
    head, rules, tail = _split_cf_config(text)
    values = {"tunnel": tunnel, "credentials-file": cred_file}
    for key, value in values.items():
        line = f"{key}: {value}"
        for part in (head, tail):
            at = next((i for i, l in enumerate(part) if l.startswith(f"{key}:")), None)
            if at is not None:
                if part[at][len(key) + 1:].strip().strip("'\"") != value:
                    part[at] = line
                break
        else:
            where = head.index("ingress:") if "ingress:" in head else len(head)
            head.insert(where, line)
    if "ingress:" not in head:
        head += ["", "ingress:"]

    wanted = [r for r in routes if "hostname" in r]
    hosts = {r["hostname"] for r in wanted}
    old_hosts = set()
    kept, catch_all = [], []
    for rule in rules:
        host = _rule_fields(rule).get("hostname")
        if not host:
            catch_all.append(rule)
        elif host in hosts:
            kept.append(rule)
            old_hosts.add(host)
    indent = "  "
    if rules:
        first = next(l for l in rules[0] if l.strip().startswith("- "))
        indent = first[: len(first) - len(first.lstrip(" "))]
    added = [
        [f"{indent}- hostname: {r['hostname']}", f"{indent}  service: {r['service']}"]
        for r in wanted if r["hostname"] not in old_hosts
    ]
    catch_all = catch_all or [[f"{indent}- service: http_status:404"]]
    body = [line for rule in kept + added + catch_all for line in rule]
    _write_text(CF_CONFIG, "\n".join(head + body + tail).rstrip("\n") + "\n")


def next_free_port(port_roots: dict[int, str], ingress: list[dict]) -> int:
    used = set(port_roots.keys())
    for r in ingress:
        m = re.search(r":(\d+)$", r.get("service", ""))
        if m:
            used.add(int(m.group(1)))
    port = 8081
    while port <= 65535:
        if port not in used:
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                    sock.bind(("127.0.0.1", port))
                return port
            except OSError:
                pass
        port += 1
    raise RuntimeError("No available local port from 8081 to 65535")


def tunnel_login_and_create(tunnel_name: str = "host-manager") -> tuple[bool, str]:
    cf_bin = find_binary("cloudflared")
    if not cf_bin:
        return False, "cloudflared is not installed"
    ensure_dirs()
    if not CF_CERT.exists():
        code, out, err = run_cmd([cf_bin, "tunnel", "login"], timeout=180)
        if code != 0 or not CF_CERT.exists():
            return False, err or out or "Cloudflare login was not completed"

    cf = parse_cf_config()
    if cf["tunnel"]:
        return True, f"Tunnel {cf['tunnel']} already configured"

    code, out, err = run_cmd([cf_bin, "tunnel", "create", tunnel_name], timeout=30)
    if code != 0:
        # Maybe tunnel already exists; check list
        l_code, l_out, _ = run_cmd([cf_bin, "tunnel", "list"], timeout=15)
        if l_code == 0:
            for line in l_out.splitlines():
                if tunnel_name in line:
                    tid = line.split()[0]
                    cred = CF_DIR / f"{tid}.json"
                    if cred.exists():
                        write_cf_config(tid, str(cred), [])
                        return True, f"Connected existing tunnel {tid}"
        return False, err or out or "Failed to create tunnel"

    m = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", out)
    if not m:
        return False, f"Tunnel created, but could not parse ID from: {out}"
    tid = m.group(1)
    cred = CF_DIR / f"{tid}.json"
    write_cf_config(tid, str(cred), [])
    service_action("cloudflared", "restart")
    return True, f"Created tunnel {tunnel_name} ({tid})"


def get_state() -> dict:
    cf = parse_cf_config()
    caddy_ports = parse_caddyfile()
    tunnel_id = cf["tunnel"]
    domains = []
    for item in cf["ingress"]:
        hostname = item.get("hostname")
        if not hostname:
            continue
        svc = item.get("service", "")
        m = re.search(r":(\d+)$", svc)
        port = int(m.group(1)) if m else None
        root = caddy_ports.get(port) if port else None
        domains.append(
            {
                "hostname": hostname,
                "service": svc,
                "port": port,
                "mode": "static" if root else "port",
                "folder": root,
            }
        )
    return {
        "os": SYSTEM,
        "cert_exists": CF_CERT.exists(),
        "tunnel_id": tunnel_id,
        "cname_target": f"{tunnel_id}.cfargotunnel.com" if tunnel_id else "",
        "installed": {
            "caddy": binary_info("caddy"),
            "cloudflared": binary_info("cloudflared"),
        },
        "services": {
            "caddy": service_status("caddy"),
            "cloudflared": service_status("cloudflared"),
        },
        "domains": domains,
    }


def is_apex_domain(hostname: str) -> bool:
    """True for example.com or example.co.in, False for blog.example.com."""
    labels = hostname.strip().lower().rstrip(".").split(".")
    if len(labels) == 3 and len(labels[2]) == 2:
        return labels[1] in ("co", "com", "net", "org", "gov", "edu", "ac")
    return len(labels) == 2


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def _resolves(hostname: str) -> bool:
    try:
        socket.getaddrinfo(hostname, 443)
        return True
    except (OSError, UnicodeError):
        return False


def _https_probe(hostname: str) -> tuple[int, dict, str]:
    """GET https://hostname without following redirects: (status, headers, start of body)."""
    opener = urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=_ssl_context()))
    req = urllib.request.Request(f"https://{hostname}/", headers={"User-Agent": "ZeroPort/1.0"})
    try:
        resp = opener.open(req, timeout=10)
    except urllib.error.HTTPError as error:
        resp = error
    with resp:
        headers = {k.lower(): v for k, v in resp.headers.items()}
        return resp.code, headers, resp.read(2048).decode("utf-8", errors="replace")


def check_domain(hostname: str) -> tuple[str, str]:
    """What a visitor gets right now, as (level, message); level is ok, warn or bad.

    Cloudflare hides the CNAME behind proxied records, so this cannot prove
    that the record points at this computer's tunnel.
    """
    if not _resolves(hostname):
        if not _resolves("cloudflare.com"):
            return "warn", "Cannot check (no internet)"
        return "bad", "No DNS record"
    try:
        status, headers, body = _https_probe(hostname)
    except Exception as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, ssl.SSLError):
            return "warn", "DNS found, HTTPS certificate problem"
        return "warn", "DNS found, site not reachable"
    if "cf-ray" not in headers:
        return "bad", "DNS points outside Cloudflare"
    if status == 530:
        if "1033" in body:
            return "bad", "DNS found, tunnel not connected"
        return "bad", "Cloudflare cannot reach the target (530)"
    if status in (502, 503, 504):
        return "warn", f"DNS found, app not responding ({status})"
    if status >= 500:
        return "warn", f"DNS found, site error ({status})"
    return "ok", "Live through Cloudflare"


def wrong_record(output: str, hostname: str) -> str | None:
    """The record cloudflared reports, if it is not the hostname that was asked for."""
    match = re.search(r"Added CNAME (\S+) which", output)
    if match and match.group(1).rstrip(".").lower() != hostname:
        return match.group(1).rstrip(".")
    return None


def _route_dns(cf_bin: str, tunnel: str, hostname: str) -> tuple[bool, str]:
    code, out, err = run_cmd([cf_bin, "tunnel", "route", "dns", tunnel, hostname])
    wrong = wrong_record(f"{out}\n{err}", hostname)
    if wrong:
        return False, (
            f"cloudflared created {wrong} instead, because its login covers a different domain. "
            f"Delete that record and add the CNAME for {hostname} by hand (see the DNS setup guide).")
    return code == 0, out or err


def create_dns_record(hostname: str) -> tuple[bool, str]:
    cf_bin = find_binary("cloudflared")
    tunnel = parse_cf_config()["tunnel"]
    if not cf_bin or not tunnel:
        return False, "Finish the tunnel setup first."
    ok, message = _route_dns(cf_bin, tunnel, hostname)
    return ok, message or f"DNS record created for {hostname}"


def add_domain(
    hostname: str,
    mode: str,
    folder: str = "",
    port_val: str = "",
    include_www: bool = True,
    subdomain: str = "",
) -> tuple[bool, dict]:
    hostname = hostname.strip().lower()
    if hostname.startswith("http://") or hostname.startswith("https://"):
        hostname = urlparse(hostname).hostname or ""
    sub = subdomain.strip().lower().strip(".")
    if sub:
        hostname = f"{sub}.{hostname}"
        include_www = False
    if not HOSTNAME_RE.match(hostname):
        return False, {"error": "Enter a valid domain name (e.g. example.com or blog.example.com)."}

    cf = parse_cf_config()
    if not cf["tunnel"]:
        return False, {"error": "Cloudflare tunnel not set up yet. Click 'Login & Setup Tunnel' first."}

    caddy_ports = parse_caddyfile()
    existing_hosts = {r.get("hostname") for r in cf["ingress"] if r.get("hostname")}
    if hostname in existing_hosts:
        return False, {"error": f"{hostname} is already configured."}

    if mode == "static":
        if not folder.strip():
            folder_path = SITES_DIR / hostname.replace(".", "-")
        else:
            folder_path = Path(folder.strip()).expanduser().resolve()
        folder_path.mkdir(parents=True, exist_ok=True)
        index_file = folder_path / "index.html"
        if not index_file.exists():
            index_file.write_text(
                f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{hostname}</title></head>"
                f"<body style='font-family:system-ui;display:grid;place-items:center;min-height:100vh;"
                f"background:#0f172a;color:#f8fafc;'><h1>{hostname} is live</h1></body></html>\n",
                encoding="utf-8",
            )
        port = next((p for p, root in caddy_ports.items() if root == str(folder_path)), None)
        if port is None:
            port = next_free_port(caddy_ports, cf["ingress"])
            caddy_ports[port] = str(folder_path)
            previous = CADDYFILE.read_text(encoding="utf-8") if CADDYFILE.exists() else None
            write_caddyfile(caddy_ports)
            caddy_bin = find_binary("caddy")
            if caddy_bin:
                code, _, err = run_cmd([caddy_bin, "validate", "--config", str(CADDYFILE), "--adapter", "caddyfile"])
                if code != 0:
                    if previous is None:
                        CADDYFILE.unlink(missing_ok=True)
                    else:
                        CADDYFILE.write_text(previous, encoding="utf-8")
                    return False, {"error": f"Caddyfile validation failed: {err}"}
            service_action("caddy", "restart")
    else:
        try:
            port = int(port_val)
        except (TypeError, ValueError):
            port = 0
        if port < 1 or port > 65535:
            return False, {"error": "Enter a valid local port (1-65535)."}

    new_hosts = [hostname]
    if include_www and not hostname.startswith("www."):
        www_host = f"www.{hostname}"
        if www_host not in existing_hosts:
            new_hosts.append(www_host)

    routes = [r for r in cf["ingress"] if r.get("hostname")]
    for h in new_hosts:
        routes.append({"hostname": h, "service": f"http://127.0.0.1:{port}"})

    write_cf_config(cf["tunnel"], cf["credentials_file"], routes)
    service_action("cloudflared", "restart")

    cf_bin = find_binary("cloudflared")
    dns_results = []
    if cf_bin:
        for h in new_hosts:
            ok, message = _route_dns(cf_bin, cf["tunnel"], h)
            dns_results.append({"hostname": h, "ok": ok, "message": message})

    return True, {
        "port": port,
        "hosts": new_hosts,
        "cname_target": f"{cf['tunnel']}.cfargotunnel.com",
        "dns_results": dns_results,
    }


def remove_domain(hostname: str) -> tuple[bool, str]:
    hostname = hostname.strip().lower()
    cf = parse_cf_config()
    routes = [r for r in cf["ingress"] if r.get("hostname")]
    removed = [r for r in routes if r.get("hostname") == hostname]
    if not removed:
        return False, f"{hostname} not found."

    remaining = [r for r in routes if r.get("hostname") != hostname]
    write_cf_config(cf["tunnel"], cf["credentials_file"], remaining)

    m = re.search(r":(\d+)$", removed[0].get("service", ""))
    if m:
        port = int(m.group(1))
        still_used = any(r.get("service", "").endswith(f":{port}") for r in remaining)
        if not still_used:
            caddy_ports = parse_caddyfile()
            if port in caddy_ports:
                del caddy_ports[port]
                write_caddyfile(caddy_ports)
                service_action("caddy", "restart")

    service_action("cloudflared", "restart")
    return True, f"Removed {hostname}"

