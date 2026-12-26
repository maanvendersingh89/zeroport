# ZeroPort (macOS & Windows)

Cross-platform desktop app for hosting multiple websites & local app ports from your Mac or Windows PC **without opening any router or firewall ports** (using Caddy + Cloudflare Tunnel).

All binaries (`caddy` and `cloudflared`) are installed into user-writable folders (`~/.local/bin` on macOS, `%LOCALAPPDATA%\HostManager\bin` on Windows) and bind strictly to `127.0.0.1` — **no admin, `sudo`, or UAC permissions required**.

## Run on macOS
- Double-click **`HostManager.app`** (or run `python3 app.py`).

## Run on Windows
- Double-click **`Run-Windows.bat`** (requires Python 3 from python.org or Microsoft Store), **or**
- Run **`build-windows-exe.bat`** once on Windows to generate a standalone **`dist\HostManager.exe`** that runs on any Windows PC without Python installed.

## First-Time Flow
1. On launch, the app automatically downloads and installs **Caddy** and **Cloudflared** if missing.
2. Click **Login & Setup Tunnel** to authorize your Cloudflare account in the browser and create your tunnel.
3. Use **Add Domain** to point any domain to a **Static Website Folder** (auto-assigns a free localhost port) or a **Local App Port** (e.g. `3000`, `8000`).
4. Double-click any domain (or click **Show DNS Setup**) to see the exact `CNAME` record to add in Cloudflare DNS.

