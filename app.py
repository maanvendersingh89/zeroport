"""ZeroPort desktop entry point."""
import sys

if __name__ == "__main__":
    if len(sys.argv) > 1:
        from cli import run_cli
        raise SystemExit(run_cli(sys.argv[1:]))
    from legacy_tk import HostManagerApp
    HostManagerApp().mainloop()
