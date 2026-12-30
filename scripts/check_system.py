"""Portable system diagnostic for Dhaaga Saree Studio (PASS / FAIL / UNAVAILABLE)."""

from __future__ import annotations

import asyncio
import importlib.util
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _row(name: str, status: str, detail: str) -> None:
    print(f"[{status:11s}] {name:28s} | {detail}")


def main() -> int:
    failures = 0
    # 1. Windows OS
    _row("Windows OS", "PASS", f"{platform.system()} {platform.release()} ({platform.version()})")

    # 2. RAM & Disk
    vm = psutil.virtual_memory()
    disk = shutil.disk_usage(ROOT)
    _row("System RAM", "PASS" if vm.total >= 8 * 1024**3 else "FAIL", f"{vm.total / 1024**3:.1f} GB total")
    _row("Workspace Disk Free", "PASS" if disk.free >= 5 * 1024**3 else "FAIL", f"{disk.free / 1024**3:.1f} GB free on {ROOT.drive or ROOT}")

    # 3. NVIDIA GPU
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader"],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
        _row("NVIDIA GPU", "PASS", out)
    except Exception:
        _row("NVIDIA GPU", "UNAVAILABLE", "No NVIDIA GPU detected (CPU fallback active)")

    # 4. Python, PyTorch & CUDA
    _row("Python", "PASS" if sys.version_info >= (3, 11) else "FAIL", sys.version.split()[0])
    if importlib.util.find_spec("torch"):
        import torch

        cuda_ok = torch.cuda.is_available()
        _row("PyTorch", "PASS", f"{torch.__version__}")
        _row("CUDA Acceleration", "PASS" if cuda_ok else "UNAVAILABLE", torch.cuda.get_device_name(0) if cuda_ok else "CPU mode")
    else:
        _row("PyTorch", "FAIL", "torch not installed in active Python")
        failures += 1

    # 5. Qwen via Ollama
    from studio import llm_assistant, segmentation, vton

    ast = llm_assistant.status()
    rec = ast["recommended_model"]
    if rec["downloaded"]:
        _row("Qwen 2.5 7B (Ollama)", "PASS", f"Ready in {ast['ollama_models_dir']}")
    else:
        _row("Qwen 2.5 7B (Ollama)", "UNAVAILABLE", f"Not pulled yet (offline fallback active)")

    # 6. YOLO weights
    yw = segmentation.weight_path("DHAAGA_YOLO_WEIGHTS", segmentation.YOLO_DEFAULTS)
    _row("YOLO Segmentation", "PASS" if yw else "UNAVAILABLE", str(yw) if yw else "Using OpenCV GrabCut fallback")

    # 7. FASHN VTON
    f_ok = vton.fashn_installed()
    _row("FASHN VTON v1.5", "PASS" if f_ok else "UNAVAILABLE", str(vton.vton_weights()) if f_ok else "Not installed (Mode B 3D active)")

    # 8. Frontend & 15 Drapes
    ui_ok = (ROOT / "frontend" / "build" / "ui.js").is_file()
    drapes = list((ROOT / "models" / "drapes").glob("*.glb"))
    avatar_ok = (ROOT / "frontend" / "public" / "stage" / "Dhaaga.glb").is_file()
    _row("React Frontend Build", "PASS" if ui_ok else "FAIL", "frontend/build/ui.js" if ui_ok else "Missing ui.js")
    if not ui_ok:
        failures += 1
    _row("3D Avatar & 15 Drapes", "PASS" if (avatar_ok and len(drapes) >= 15) else "FAIL", f"Dhaaga.glb={avatar_ok}, drapes={len(drapes)}/15")
    if not (avatar_ok and len(drapes) >= 15):
        failures += 1

    # 9. Backend FastAPI & MCP
    try:
        from studio.app import app

        _row("FastAPI Backend", "PASS", f"{len(app.routes)} routes loaded")
    except Exception as e:
        _row("FastAPI Backend", "FAIL", str(e)[:80])
        failures += 1

    try:
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def _chk():
            p = StdioServerParameters(command=sys.executable, args=["-m", "studio.tools"], cwd=str(ROOT))
            async with stdio_client(p) as (r, w):
                async with ClientSession(r, w) as s:
                    await s.initialize()
                    return len((await s.list_tools()).tools)

        cnt = asyncio.run(_chk())
        _row("MCP Tools Server", "PASS" if cnt >= 10 else "FAIL", f"{cnt} MCP tools active")
    except Exception as e:
        _row("MCP Tools Server", "FAIL", str(e)[:80])
        failures += 1

    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
