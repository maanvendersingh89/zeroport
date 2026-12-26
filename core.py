#!/usr/bin/env python3
"""Cross-platform (macOS + Windows) core for Caddy + Cloudflare Tunnel management.
Runs strictly in user space — no admin/sudo/UAC permissions required.
"""

import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import plistlib
import ssl
import subprocess
import tarfile
import threading
import time
from typing import Callable
from urllib.parse import urlparse
import urllib.request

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

    try:
        if name == "caddy":
            url = f"https://caddyserver.com/api/download?os={os_slug}&arch={arch}"
            emit(0.0, f"Downloading Caddy ({os_slug}/{arch})...")
            tmp = bin_dir / f"{exe_name('caddy')}.tmp"
            _download_file(url, tmp, label="caddy", progress_cb=emit, cancel_event=cancel_event)
            emit(100.0, "Installing Caddy...")
            if not IS_WIN:
                tmp.chmod(0o755)
            tmp.replace(target)
            if not CADDYFILE.exists():
                write_caddyfile({})
        else:
            if IS_WIN:
                url = f"https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-{arch}.exe"
                emit(0.0, f"Downloading cloudflared (windows/{arch})...")
                tmp = bin_dir / "cloudflared.exe.tmp"
                _download_file(url, tmp, label="cloudflared", progress_cb=emit, cancel_event=cancel_event)
                emit(100.0, "Installing cloudflared...")
                tmp.replace(target)
            else:
                url = f"https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-darwin-{arch}.tgz"
                emit(0.0, f"Downloading cloudflared (darwin/{arch})...")
                tgz = bin_dir / "cloudflared.tgz"
                _download_file(url, tgz, label="cloudflared", progress_cb=emit, cancel_event=cancel_event)
                emit(100.0, "Extracting and installing cloudflared...")
                # Never extract archive paths directly into the user's filesystem.
                # Only copy the expected regular file to our chosen destination.
                tmp = bin_dir / "cloudflared.tmp"
                try:
                    with tarfile.open(tgz, "r:gz") as tf:
                        members = [m for m in tf.getmembers() if m.name in ("cloudflared", "./cloudflared") and m.isfile()]
                        if len(members) != 1 or members[0].size > 512 * 1024 * 1024:
                            raise RuntimeError("Invalid cloudflared archive")
                        with tf.extractfile(members[0]) as src, tmp.open("wb") as dst:
                            shutil.copyfileobj(src, dst)
                    tmp.chmod(0o755)
                    tmp.replace(target)
                finally:
                    tgz.unlink(missing_ok=True)
                    tmp.unlink(missing_ok=True)
    except DownloadCancelledError:
        return False, f"Stopped {name} installation"
    except Exception as exc:
        return False, f"Failed to install {name}: {exc}"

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
    return {"running": False, "pid": None}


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
        proc = _PROCS.get(name)
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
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
        return True, f"Started (PID {_PROCS[name].pid})"
    return False, "Invalid action"


def parse_caddyfile() -> dict[int, str]:
    if not CADDYFILE.exists():
        return {}
    text = CADDYFILE.read_text(encoding="utf-8")
    blocks: dict[int, str] = {}
    for match in re.finditer(r":(\d+)\s*\{([^}]*)\}", text, re.DOTALL):
        port = int(match.group(1))
        root_m = re.search(r"^\s*root\s+\*\s+(.+)$", match.group(2), re.MULTILINE)
        if root_m:
            blocks[port] = root_m.group(1).strip()
    return blocks


def write_caddyfile(port_roots: dict[int, str]) -> None:
    lines = ["{", "\tauto_https off", "\tadmin off", "}", ""]
    for port in sorted(port_roots):
        root = port_roots[port]
        lines.extend(
            [
                f":{port} {{",
                "\tbind 127.0.0.1",
                f"\troot * {root}",
                "\tfile_server",
                "\tencode gzip",
                "\theader {",
                "\t\tX-Content-Type-Options nosniff",
                "\t\tX-Frame-Options SAMEORIGIN",
                "\t\tReferrer-Policy strict-origin-when-cross-origin",
                "\t\t-Server",
                "\t}",
                "}",
                "",
            ]
        )
    CADDYFILE.write_text("\n".join(lines), encoding="utf-8")


def parse_cf_config() -> dict:
    if not CF_CONFIG.exists():
        return {"tunnel": "", "credentials_file": "", "ingress": []}
    lines = CF_CONFIG.read_text(encoding="utf-8").splitlines()
    tunnel, cred_file = "", ""
    ingress: list[dict] = []
    in_ingress = False
    current: dict | None = None

    for raw in lines:
        stripped = raw.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped.startswith("tunnel:"):
            tunnel = stripped.split(":", 1)[1].strip()
        elif stripped.startswith("credentials-file:"):
            cred_file = stripped.split(":", 1)[1].strip()
        elif stripped == "ingress:":
            in_ingress = True
        elif in_ingress:
            if stripped.startswith("- "):
                if current:
                    ingress.append(current)
                current = {}
                rest = stripped[2:].strip()
                if ":" in rest:
                    k, v = rest.split(":", 1)
                    current[k.strip()] = v.strip()
            elif current is not None and ":" in stripped:
                k, v = stripped.split(":", 1)
                current[k.strip()] = v.strip()
    if current:
        ingress.append(current)
    return {"tunnel": tunnel, "credentials_file": cred_file, "ingress": ingress}


def write_cf_config(tunnel: str, cred_file: str, routes: list[dict]) -> None:
    lines = [f"tunnel: {tunnel}", f"credentials-file: {cred_file}", "", "ingress:"]
    for r in routes:
        if "hostname" in r:
            lines.append(f"  - hostname: {r['hostname']}")
            lines.append(f"    service: {r['service']}")
    lines.append("  - service: http_status:404")
    lines.append("")
    CF_CONFIG.write_text("\n".join(lines), encoding="utf-8")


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
            write_caddyfile(caddy_ports)
            caddy_bin = find_binary("caddy")
            if caddy_bin:
                code, _, err = run_cmd([caddy_bin, "validate", "--config", str(CADDYFILE), "--adapter", "caddyfile"])
                if code != 0:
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
            code, out, err = run_cmd([cf_bin, "tunnel", "route", "dns", cf["tunnel"], h])
            dns_results.append({"hostname": h, "ok": code == 0, "message": out or err})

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

