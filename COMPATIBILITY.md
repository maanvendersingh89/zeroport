# ZeroPort compatibility update — source preview

This is an incremental update to the supplied Python/Tkinter project, not a signed production release. The original interface and CLI are retained.

## Changes
- macOS launcher resolves the project directory instead of a developer-specific absolute path. Keep HostManager.app next to app.py and core.py.
- Local static-site port allocation now checks whether 127.0.0.1 can be bound. This is a best-effort check: another process can claim the port before Caddy starts.
- macOS cloudflared archive installation copies only the expected regular file instead of extracting arbitrary archive paths.
- New LaunchAgent files are generated with plistlib for correct XML escaping. Existing agents are not rewritten.
- Windows start avoids starting a second copy tracked by this app; parent log handles are closed after spawning.

## Limitations and next steps
- This is NOT a verified compatibility matrix. No Windows or macOS runtime tests were performed. Test on each supported OS and architecture before distribution.
- Python 3.10+ is required by the source type syntax; Tkinter is required for the GUI. Specific Python builds may have higher OS minimums.
- The original install scripts still use Homebrew/winget and the downloader still selects latest releases. These are not suitable for guaranteeing legacy OS support. Pin tested versions and trusted SHA-256 hashes per OS/architecture before shipping; verify all downloads and use a signed release manifest.
- Windows process tracking remains in memory and does not survive closing/reopening the app. A persistent per-user service supervisor is still needed. Do not terminate arbitrary processes by name.
- The macOS app bundle is a launcher, not a self-contained signed/notarized app. The Windows build script requires Python and PyInstaller and has not been tested here.
- Existing HTML is not connected to a browser API. The native Tkinter GUI remains the primary interface. No new network listener or public management API was added.
- Cloudflare Tunnel uses outbound connections; public domain routes expose the selected local service to the internet. Protect private apps with authentication/Cloudflare Access. Do not expose an unauthenticated admin interface. Existing config and credential files may contain secrets.
- Existing config writers are not transactional; back up ~/Sites/Caddyfile and ~/.cloudflared/config.yml before testing. Existing DNS records are not automatically removed by the app.

## Run from source
Install a compatible Python 3.10+ with Tkinter, then run `python3 app.py` on macOS or `python app.py` on Windows. The app's existing first-run setup may download Caddy and cloudflared and start services. Review the code and network access before running. Use the GUI to log into Cloudflare and configure a domain you control.

CLI: `python app.py --help` (use python3 on macOS).

## Local checks
`python -m unittest discover -s tests -v` with the project root on PYTHONPATH. Tests cover port selection only, not real services or OS compatibility.

## Packaging roadmap
Build and sign separately for each supported OS/CPU; use a tested minimum OS for each build. Bundle a compatible Python/Tk runtime, pin and verify tool artifacts, and test clean machines, firewall prompts, tunnel login, upgrades, and uninstall. Avoid automatic admin elevation. Keep legacy builds separate where current runtimes cannot run.
