@echo off
setlocal
cd /d "%~dp0"
python --version >nul 2>&1 || (
    echo ERROR: Python 3.12+ is required on PATH.
    pause
    exit /b 1
)
powershell -ExecutionPolicy Bypass -File "%~dp0scripts\install_windows.ps1"
if errorlevel 1 (
    echo Installation encountered an error.
    pause
    exit /b 1
)
echo.
echo Setup finished. Run START.bat to launch Dhaaga Saree Studio.
pause
