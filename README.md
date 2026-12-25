# ZeroPort

**Securely publish local websites and applications to the internet.**

ZeroPort is a modern, cross-platform desktop application for macOS and Windows. It simplifies hosting multiple websites and exposing local applications using Caddy and Cloudflare Tunnel, without opening inbound router or firewall ports.

## Features

- Modern desktop interface built with PySide6
- Custom transparent ZeroPort shield icon
- Multiple domain and website management
- Static website hosting
- Local application port forwarding
- Cloudflare Tunnel integration
- Caddy reverse proxy management
- Service status monitoring
- Application logs
- Automated installer builds
- Standalone desktop application

## Supported Platforms

| Platform | Package |
|---|---|
| macOS Apple Silicon | `.dmg` |
| macOS Intel | `.dmg` |
| Windows 64-bit | `.exe` installer |

## Architecture

```text
Internet
    |
Cloudflare
    |
Cloudflare Tunnel
    |
ZeroPort
    |
Caddy / Local Application
```

ZeroPort uses outbound Cloudflare Tunnel connections, eliminating the need for inbound port forwarding.

## Installation

Download the appropriate installer from the GitHub Actions build artifacts or published releases.

### macOS

1. Download the appropriate `.dmg` file.
2. Open the disk image.
3. Install ZeroPort into Applications.
4. Launch ZeroPort.

### Windows

1. Download the Windows installer.
2. Run the `.exe` installer.
3. Follow the installation instructions.
4. Launch ZeroPort from the Start menu.

Standalone builds bundle Python and Qt, so users do not need to install them separately.

## First-Time Setup

1. Launch ZeroPort.
2. Allow ZeroPort to download Caddy and Cloudflared if required.
3. Select **Login & Setup Tunnel**.
4. Authorize your Cloudflare account.
5. Create or configure your tunnel.
6. Select **Add Domain**.
7. Choose a static website folder or local application port.
8. Configure the required Cloudflare DNS record.

## Hosting Options

### Static Websites

Host HTML, CSS, JavaScript and other static website files by selecting a website folder.

### Local Applications

Publish applications running on local ports, such as:

- `localhost:3000`
- `localhost:5000`
- `localhost:8000`
- `localhost:8080`

## Security

- No inbound router port forwarding required.
- Local services should bind to localhost.
- Encrypted connections through Cloudflare Tunnel.
- User-level dependency installation where supported.
- No administrator privileges required for normal operation.

Publicly exposed applications should still use appropriate authentication and access controls.

## Dependencies

- Python
- PySide6
- PyInstaller
- Caddy
- Cloudflared

Python and PySide6 are bundled into standalone application builds. Caddy and Cloudflared are managed separately.

## Development

```bash
pip install -r requirements.txt
python app.py
```

## Automated Builds

GitHub Actions is configured to build platform-specific installers.

Expected build artifacts:

- `ZeroPort-macOS-arm64.dmg`
- `ZeroPort-macOS-x64.dmg`
- `ZeroPort-Windows-x64-Setup.exe`

Open the **Actions** tab in this repository to run the installer build workflow.

## Project Status

ZeroPort is under active development. Installer compatibility and platform-specific builds require testing.

Unsigned builds may display operating system security warnings.

## Repository

[ZeroPort on GitHub](https://github.com/maanvendersingh89/zeroport)
