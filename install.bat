@echo off
setlocal
set "APP_DIR=%~dp0"

where python >nul 2>&1
if errorlevel 1 (
    echo Python not found. Installing Python 3 via winget...
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
)

echo Installing Caddy and Cloudflared...
python "%APP_DIR%app.py" install all
if errorlevel 1 (
    winget install -e --id CaddyServer.Caddy --accept-package-agreements --accept-source-agreements
    winget install -e --id Cloudflare.cloudflared --accept-package-agreements --accept-source-agreements
)

if "%~1"=="--install-only" exit /b 0
start "" pythonw "%APP_DIR%app.py"

