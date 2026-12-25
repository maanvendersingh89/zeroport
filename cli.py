import sys
import core
def run_cli(argv: list[str]) -> int:
    if not argv:
        return -1
    cmd = argv[0].strip().lower()
    if cmd in ("-h", "--help", "help"):
        print(
            "ZeroPort CLI\n"
            "Usage:\n"
            "  python3 app.py                       Launch desktop GUI\n"
            "  python3 app.py install all           Install or update Caddy and Cloudflared\n"
            "  python3 app.py install caddy         Install or update Caddy\n"
            "  python3 app.py install cloudflare    Install or update Cloudflared\n"
            "  python3 app.py remove all            Stop and remove Caddy and Cloudflared\n"
            "  python3 app.py remove caddy          Stop and remove Caddy\n"
            "  python3 app.py remove cloudflare     Stop and remove Cloudflared\n"
            "  python3 app.py status                Show install and service status"
        )
        return 0
    if cmd == "status":
        st = core.get_state()
        for pkg in ("caddy", "cloudflared"):
            inst = st["installed"][pkg]
            svc = st["services"][pkg]
            ver = inst["version"] if inst["installed"] else "not installed"
            size_part = f" ({inst['size']})" if inst.get("size") else ""
            state = f"running (PID {svc['pid']})" if svc["running"] else "stopped"
            print(f"{pkg}: {ver}{size_part} | {state}")
        return 0
    if cmd in ("install", "remove", "uninstall"):
        if len(argv) < 2:
            print(f"Missing target for '{cmd}'. Use: all, caddy, or cloudflare (cloudflared).", file=sys.stderr)
            return 2
        raw_target = argv[1].strip().lower()
        if raw_target == "all":
            targets = ["caddy", "cloudflared"]
        else:
            target = core.normalize_pkg_name(raw_target)
            if target not in ("caddy", "cloudflared"):
                print(f"Unknown target '{argv[1]}'. Use: all, caddy, or cloudflare (cloudflared).", file=sys.stderr)
                return 2
            targets = [target]
        def cli_progress(_pct: float | None, msg: str) -> None:
            print(f"\r{msg:<72}", end="", flush=True)

        all_ok = True
        for t in targets:
            if cmd == "install":
                ok, msg = core.install_binary(t, progress_cb=cli_progress)
                print()
            else:
                ok, msg = core.remove_binary(t, log_cb=print)
            print(f"{t}: {msg}")
            all_ok = all_ok and ok
        return 0 if all_ok else 1
    print(f"Unknown command '{argv[0]}'. Run with --help for usage.", file=sys.stderr)
    return 2


