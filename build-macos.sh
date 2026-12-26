#!/bin/bash
set -eu
cd "$(dirname "$0")"
python3 -m venv .build-venv
.build-venv/bin/python -m pip install -r requirements-build.txt
.build-venv/bin/python -m PyInstaller --noconfirm --clean --windowed --onedir --name ZeroPort --icon HostManager.app/Contents/Resources/ZeroPort.icns --add-data "assets:assets" --collect-data certifi --exclude-module PySide6 app.py
echo "Build complete: dist/ZeroPort.app"
