"""VRAM-aware lazy model management, graphics presets, and E: drive cache helpers."""

import gc
import importlib.util
import os
import shutil
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

GRAPHICS_PRESETS = {
    "low": {"texture_scale": 0.5, "max_tex": 512, "anisotropy": 1, "label": "Low (512 px)"},
    "medium": {"texture_scale": 0.75, "max_tex": 768, "anisotropy": 2, "label": "Medium (768 px)"},
    "high": {"texture_scale": 1.0, "max_tex": 1024, "anisotropy": 4, "label": "High (1024 px)"},
    "ultra": {"texture_scale": 1.5, "max_tex": 1536, "anisotropy": 8, "label": "Ultra (1536 px)"},
}

_LOADED_MODELS = {}


def cache_dir() -> Path:
    """Return a writable cache directory, preferring E: drive / parent .cache."""
    raw = os.getenv("DHAAGA_CACHE", "").strip()
    base = Path(raw).expanduser().resolve() if raw else ROOT.parent / ".cache"
    base.mkdir(parents=True, exist_ok=True)
    return base


def configure_env_caches() -> Path:
    """Keep PyTorch, HuggingFace and Ultralytics caches on the workspace drive."""
    base = cache_dir()
    os.environ.setdefault("TORCH_HOME", str(base / "torch"))
    os.environ.setdefault("HF_HOME", str(base / "huggingface"))
    os.environ.setdefault("YOLO_CONFIG_DIR", str(base / "ultralytics"))
    return base


def vram_info() -> dict:
    """Query live CUDA VRAM usage via PyTorch if available; safe CPU fallback."""
    if importlib.util.find_spec("torch"):
        try:
            import torch

            if torch.cuda.is_available():
                free_b, total_b = torch.cuda.mem_get_info(0)
                alloc_b = torch.cuda.memory_allocated(0)
                return {
                    "available": True,
                    "device": torch.cuda.get_device_name(0),
                    "total_mb": int(total_b // 1024**2),
                    "free_mb": int(free_b // 1024**2),
                    "allocated_mb": int(alloc_b // 1024**2),
                }
        except (OSError, RuntimeError):
            pass
    return {"available": False, "device": "cpu", "total_mb": 0, "free_mb": 0, "allocated_mb": 0}


def default_preset() -> str:
    """Choose a sensible graphics preset for the detected hardware."""
    info = vram_info()
    if info["available"] and info["total_mb"] >= 10000:
        return "high"
    if info["available"] and info["total_mb"] >= 4000:
        return "medium"
    return "low"


def preset_config(name: str | None = None) -> dict:
    key = (name or os.getenv("DHAAGA_GRAPHICS", "")).strip().lower()
    if key not in GRAPHICS_PRESETS:
        key = default_preset()
    return {"name": key, **GRAPHICS_PRESETS[key]}


def register_model(name: str, model_obj):
    """Track a lazily loaded model so it can be unloaded before heavy jobs."""
    _LOADED_MODELS[name] = model_obj
    return model_obj


def unload_model(name: str) -> bool:
    obj = _LOADED_MODELS.pop(name, None)
    if obj is None:
        return False
    del obj
    gc.collect()
    if importlib.util.find_spec("torch"):
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except (OSError, RuntimeError):
            pass
    return True


def unload_all() -> int:
    count = len(_LOADED_MODELS)
    _LOADED_MODELS.clear()
    gc.collect()
    if importlib.util.find_spec("torch"):
        try:
            import torch

            if torch.cuda.is_available():
                torch.cuda.empty_cache()
        except (OSError, RuntimeError):
            pass
    return count


@contextmanager
def cuda_oom_guard():
    """Release cached GPU memory if an out-of-memory error occurs."""
    try:
        yield
    except RuntimeError as exc:
        if "out of memory" in str(exc).lower():
            unload_all()
        raise


def telemetry() -> dict:
    """Return actual hardware, VRAM, cache and disk usage without fabrication."""
    usage = shutil.disk_usage(ROOT)
    return {
        "vram": vram_info(),
        "preset": preset_config(),
        "loaded_models": sorted(_LOADED_MODELS.keys()),
        "cache_dir": str(cache_dir()),
        "disk_free_gb": round(usage.free / 1024**3, 2),
        "disk_total_gb": round(usage.total / 1024**3, 2),
    }
