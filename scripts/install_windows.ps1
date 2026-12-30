# Portable Windows Installer for Dhaaga Saree Studio
param(
    [string]$CacheRoot = "",
    [switch]$InstallQwen,
    [switch]$InstallVton,
    [switch]$InstallYolo,
    [switch]$NonInteractive
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
Set-Location $ProjectRoot

if (-not $CacheRoot) {
    $CacheRoot = Join-Path (Split-Path -Parent $ProjectRoot) ".cache"
}
$DataRoot = Join-Path $ProjectRoot "data"
$OllamaDir = Join-Path $CacheRoot "ollama"
$VtonDir = Join-Path $CacheRoot "fashn-vton-1.5"
$VtonWeights = Join-Path $VtonDir "weights"
$YoloDir = Join-Path $CacheRoot "ultralytics"

Write-Host "=== Dhaaga Saree Studio Portable Setup ==="
Write-Host "Project Root : $ProjectRoot"
Write-Host "Cache Root   : $CacheRoot"

# 1. Hardware & OS Detection
$os = (Get-CimInstance Win32_OperatingSystem)
$ramGb = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
$driveLetter = $ProjectRoot.Substring(0, 1)
$freeGb = [math]::Round((Get-PSDrive $driveLetter).Free / 1GB, 1)
Write-Host "OS           : $($os.Caption) ($($os.Version))"
Write-Host "System RAM   : $ramGb GB"
Write-Host "Drive $driveLetter`: Free : $freeGb GB"

$hasGpu = $false
try {
    $gpuInfo = & nvidia-smi --query-gpu=name,memory.total --format=csv,noheader 2>$null
    if ($LASTEXITCODE -eq 0 -and $gpuInfo) {
        $hasGpu = $true
        Write-Host "NVIDIA GPU   : $gpuInfo"
    }
} catch {}
if (-not $hasGpu) {
    Write-Host "NVIDIA GPU   : Not detected (CPU fallback will be used)"
}

# 2. Directories
foreach ($d in @($DataRoot, $CacheRoot, $OllamaDir, $VtonDir, $YoloDir, (Join-Path $CacheRoot "tmp"))) {
    New-Item -ItemType Directory -Force -Path $d | Out-Null
}

# 3. Main Python .venv
if (-not (Test-Path ".venv\Scripts\python.exe")) {
    Write-Host "Creating main .venv ..."
    python -m venv .venv
}
.\.venv\Scripts\python.exe -m pip install --upgrade pip
if ($hasGpu) {
    Write-Host "Installing CUDA PyTorch (cu126) if not already satisfied..."
    try {
        .\.venv\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
    } catch {
        Write-Host "CUDA PyTorch index unavailable; falling back to default requirements.txt"
    }
}
.\.venv\Scripts\python.exe -m pip install -r requirements.txt

# 4. Portable .env (create only if missing)
if (-not (Test-Path ".env")) {
    @"
DHAAGA_HOST=127.0.0.1
DHAAGA_PORT=8000
DHAAGA_DATA=$DataRoot
DHAAGA_CACHE=$CacheRoot
DHAAGA_VTON_PYTHON=$ProjectRoot\.venv-vton\Scripts\python.exe
DHAAGA_VTON_WEIGHTS=$VtonWeights
OLLAMA_MODELS=$OllamaDir
"@ | Set-Content -Path ".env" -Encoding UTF8
    Write-Host "Created portable .env"
}

[Environment]::SetEnvironmentVariable("OLLAMA_MODELS", $OllamaDir, "User")
$env:OLLAMA_MODELS = $OllamaDir

# 5. Optional AI Models (require explicit approval or flags)
if (-not $NonInteractive) {
    if (-not $InstallQwen) {
        $ans = Read-Host "Download Qwen 2.5 7B Instruct (~4.7 GB, Apache-2.0) to $OllamaDir? [y/N]"
        $InstallQwen = ($ans -match "^[Yy]")
    }
    if (-not $InstallYolo) {
        $ans = Read-Host "Download YOLOv8n-seg baseline weights (~7 MB, AGPL-3.0)? [y/N]"
        $InstallYolo = ($ans -match "^[Yy]")
    }
    if (-not $InstallVton) {
        $ans = Read-Host "Install FASHN VTON v1.5 in .venv-vton (Research-Only NSCL parser)? [y/N]"
        $InstallVton = ($ans -match "^[Yy]")
    }
}

if ($InstallQwen -and (Get-Command ollama -ErrorAction SilentlyContinue)) {
    ollama pull qwen2.5:7b-instruct-q4_K_M
}

if ($InstallYolo) {
    $env:YOLO_CONFIG_DIR = $YoloDir
    .\.venv\Scripts\python.exe -c "from ultralytics import YOLO; YOLO('yolov8n-seg.pt')"
}

if ($InstallVton) {
    if (-not (Test-Path ".venv-vton\Scripts\python.exe")) {
        python -m venv .venv-vton
    }
    .\.venv-vton\Scripts\python.exe -m pip install --upgrade pip
    if ($hasGpu) {
        .\.venv-vton\Scripts\python.exe -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
    }
    .\.venv-vton\Scripts\python.exe -m pip install fashn-vton
    Write-Host "Download FASHN weights from https://huggingface.co/fashn-ai/fashn-vton-1.5 into $VtonWeights"
}

# 6. React Frontend Build (if Node.js is present; otherwise bundled ui.js is used)
if (Get-Command npm.cmd -ErrorAction SilentlyContinue) {
    Push-Location frontend
    if (-not (Test-Path "node_modules")) { npm.cmd ci }
    npm.cmd run build
    Pop-Location
}

# 7. Run System Diagnostic
.\.venv\Scripts\python.exe scripts\check_system.py
