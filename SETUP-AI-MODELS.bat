@echo off
setlocal
cd /d "%~dp0"
if not defined DHAAGA_CACHE set "DHAAGA_CACHE=%~dp0..\.cache"
if not defined OLLAMA_MODELS set "OLLAMA_MODELS=%DHAAGA_CACHE%\ollama"
if not exist "%OLLAMA_MODELS%" mkdir "%OLLAMA_MODELS%"

echo === Dhaaga Saree Studio AI Model Setup ===
nvidia-smi --query-gpu=name,memory.total,memory.free --format=csv,noheader 2>nul || echo CPU-only mode (no NVIDIA GPU detected)

echo.
echo [1/3] Local LLM (Qwen 2.5 7B Instruct Q4_K_M - Apache-2.0)
ollama --version >nul 2>&1
if errorlevel 1 (
    echo Ollama not found on PATH. Offline deterministic assistant remains active.
) else (
    echo Pulling qwen2.5:7b-instruct-q4_K_M into %OLLAMA_MODELS% ...
    ollama pull qwen2.5:7b-instruct-q4_K_M
)

echo.
echo [2/3] YOLO Segmentation Baseline (AGPL-3.0)
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" -c "from studio import segmentation; print('YOLO weights:', segmentation.weight_path('DHAAGA_YOLO_WEIGHTS', segmentation.YOLO_DEFAULTS))"
) else (
    echo Run INSTALL.bat first to create .venv.
)
echo Custom saree-yolo.pt can be trained using tools\import_local_dataset.py and tools\train_saree_yolo.py.

echo.
echo [3/3] Virtual Try-On (FASHN VTON v1.5 - Research-Only)
echo Weights: Apache-2.0 (https://huggingface.co/fashn-ai/fashn-vton-1.5)
echo Note: fashn-human-parser inherits NVIDIA SegFormer NSCL (Non-Commercial Research Only).
echo Set DHAAGA_VTON_PYTHON and DHAAGA_VTON_WEIGHTS in .env if installing .venv-vton separately.
