@echo off
where pythonw >nul 2>&1
if errorlevel 1 (
    call "%~dp0install.bat"
    exit /b
)
start "" pythonw "%~dp0app.py"
