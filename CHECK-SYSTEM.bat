@echo off
setlocal
cd /d "%~dp0"
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0scripts\check_system.py"
) else (
    python "%~dp0scripts\check_system.py"
)
if errorlevel 1 (
    echo.
    echo One or more required checks FAILED.
    exit /b 1
)
echo.
echo System check completed with 0 required failures.
