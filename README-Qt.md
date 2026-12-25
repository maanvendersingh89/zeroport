# ZeroPort Qt desktop preview

The new app.py launches a PySide6 desktop interface using the existing core.py backend. The original Tk UI is retained as legacy_tk.py; it is not needed for the Qt GUI. Existing configuration paths are unchanged.

## Run from source
Use a supported Python 3.10+ environment (actual minimum depends on selected Qt/PyInstaller versions):
```
python -m pip install -r requirements.txt
python app.py
```
On macOS use python3 if needed. CLI commands remain available from source, e.g. `python app.py status`.

## Build on each target OS
Windows: run `build-windows-exe.bat` with Python installed on the build machine. Distribute the entire `dist/ZeroPort` folder, not just the exe.
macOS: run `bash build-macos.sh` with Python installed on the build machine. Output: `dist/ZeroPort.app`. Build separately for each CPU architecture and supported OS. A compatible Python/Qt build is required for older systems.

The packaged app includes Python and Qt; end users do not need to install them. These scripts do not produce signed installers or notarized releases. Caddy and cloudflared are installed separately by the app after user confirmation and require internet access. The interface itself can open offline. Upstream downloads use the existing backend; release pinning and checksum verification are still needed before production distribution.

## Safety and limitations
Back up ~/Sites/Caddyfile and ~/.cloudflared/config.yml before testing. Publishing a domain can expose the selected local service to the internet; protect private services with authentication. DNS records may remain after removal. Windows service tracking in the existing backend is process-local and does not survive closing the app. Existing macOS launch agents are retained. Review COMPATIBILITY.md for inherited limitations. No real Cloudflare login or OS-specific packaging has been tested in this preview.
