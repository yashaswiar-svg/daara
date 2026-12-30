@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0.venv\Scripts\python.exe" (
    echo ERROR: .venv not found. Please run INSTALL.bat first.
    pause
    exit /b 1
)
if not exist "%~dp0frontend\build\ui.js" (
    echo ERROR: frontend\build\ui.js missing. Run INSTALL.bat or "cd frontend && npm run build".
    pause
    exit /b 1
)

if not defined DHAAGA_CACHE set "DHAAGA_CACHE=%~dp0..\.cache"
if not defined OLLAMA_MODELS set "OLLAMA_MODELS=%DHAAGA_CACHE%\ollama"

ollama --version >nul 2>&1
if not errorlevel 1 (
    powershell -Command "try { Invoke-WebRequest -UseBasicParsing http://127.0.0.1:11434/api/tags -TimeoutSec 1 | Out-Null; exit 0 } catch { exit 1 }"
    if errorlevel 1 (
        echo Starting local Ollama service with OLLAMA_MODELS=%OLLAMA_MODELS% ...
        start "" /B ollama serve >nul 2>&1
        timeout /t 2 /nobreak >nul
    )
)

echo Starting Dhaaga Saree Studio at http://127.0.0.1:8000/ ...
"%~dp0.venv\Scripts\python.exe" "%~dp0launch.py"
