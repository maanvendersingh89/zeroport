@echo off
cd /d "%~dp0"
python -m venv .build-venv || exit /b 1
.build-venv\Scripts\python -m pip install -r requirements-build.txt || exit /b 1
.build-venv\Scripts\python -m PyInstaller --noconfirm --clean --windowed --onedir --name ZeroPort --icon assets\zeroport.ico --add-data "assets;assets" --collect-data certifi --exclude-module PySide6 app.py || exit /b 1
echo Build complete: dist\ZeroPort\ZeroPort.exe
