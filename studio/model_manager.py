"""Phase 16.6: Central AI Model Manager — inventory, licences, VRAM/storage, and safe switching."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import psutil

from . import gpu, llm_assistant, segmentation, store, vton


def _dir_size_mb(path: Path) -> float:
    if not path.exists():
        return 0.0
    total = 0
    for p in path.rglob("*"):
        if p.is_file():
            try:
                total += p.stat().st_size
            except OSError:
                pass
    return round(total / (1024 * 1024), 1)


def _state_path(owner: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in (owner or "local"))[:48] or "local"
    d = store.DATA / "owners" / safe
    d.mkdir(parents=True, exist_ok=True)
    return d / "model_manager.json"


def _load_active(owner: str) -> dict:
    p = _state_path(owner)
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "assistant": "offline",
        "vton": "fashn_vton_1_5",
        "segmentation": "opencv_grabcut",
    }


def get_manager_status(owner: str = "local") -> dict:
    cuda = segmentation.cuda_info()
    vm = psutil.virtual_memory()
    cache = gpu.cache_dir()
    e_free_gb = round(shutil.disk_usage(cache if cache.exists() else store.ROOT).free / (1024**3), 2)
    ast = llm_assistant.status()
    ast_by_id = {p["id"]: p for p in ast["providers"]}
    vton_st = vton.status()
    fashn = next((p for p in vton_st["providers"] if p["id"] == "fashn_vton_1_5"), {})
    yolo_w = segmentation.weight_path("DHAAGA_YOLO_WEIGHTS", segmentation.YOLO_DEFAULTS)

    models = [
        {
            "id": "opencv_grabcut",
            "capability": "segmentation",
            "name": "OpenCV GrabCut + Colour Clustering",
            "purpose": "Saree component extraction and original-pixel cutout",
            "installed": True,
            "available": True,
            "license": "Apache-2.0",
            "commercial_eligible": True,
            "storage_mb": 0.0,
            "vram_estimate_mb": 0,
            "health": "ready",
        },
        {
            "id": "yolo_seg",
            "capability": "segmentation",
            "name": "YOLOv8 Person/Foreground Segmentation",
            "purpose": "Person & foreground exclusion (generic, not saree-component trained)",
            "installed": bool(yolo_w),
            "available": bool(yolo_w),
            "license": "AGPL-3.0 (Ultralytics)",
            "commercial_eligible": False,
            "storage_mb": round(yolo_w.stat().st_size / (1024 * 1024), 1) if yolo_w else 0.0,
            "vram_estimate_mb": 450 if cuda["available"] else 0,
            "health": "ready" if yolo_w else "missing_weights",
        },
        {
            "id": "fashn_vton_1_5",
            "capability": "vton",
            "name": "FASHN VTON v1.5",
            "purpose": "Mode C/D photorealistic virtual try-on",
            "installed": bool(fashn.get("installed")),
            "available": bool(fashn.get("installed")),
            "license": "Apache-2.0 weights + NSCL SegFormer parser",
            "commercial_eligible": bool(fashn.get("commercial_permitted")),
            "storage_mb": _dir_size_mb(vton.vton_weights()),
            "vram_estimate_mb": 3727,
            "health": "ready_research_only" if fashn.get("installed") else "missing_weights",
        },
        {
            "id": "offline",
            "capability": "assistant",
            "name": "Offline Deterministic Command Parser",
            "purpose": "Bounded MCP tool & design command routing",
            "installed": True,
            "available": True,
            "license": "Local project code",
            "commercial_eligible": True,
            "storage_mb": 0.0,
            "vram_estimate_mb": 0,
            "health": "ready",
        },
        {
            "id": "ollama",
            "capability": "assistant",
            "name": "Ollama Local LLM",
            "purpose": "Optional local conversational assistant (recommended: qwen2.5:7b-instruct-q4_K_M)",
            "installed": bool(ast_by_id.get("ollama", {}).get("models")),
            "available": bool(ast_by_id.get("ollama", {}).get("available")),
            "license": "Model-dependent (recommended Qwen 2.5 7B: Apache-2.0)",
            "commercial_eligible": True,
            "storage_mb": 0.0,
            "vram_estimate_mb": 5200,
            "health": "ready" if ast_by_id.get("ollama", {}).get("available") else "no_local_model_pulled",
        },
        {
            "id": "api",
            "capability": "assistant",
            "name": "External Cloud LLM API",
            "purpose": "Optional authorised external LLM (requires explicit consent)",
            "installed": False,
            "available": bool(ast_by_id.get("api", {}).get("available")),
            "license": "Provider commercial terms",
            "commercial_eligible": True,
            "storage_mb": 0.0,
            "vram_estimate_mb": 0,
            "health": "configured" if ast_by_id.get("api", {}).get("available") else "not_configured",
        },
    ]

    active = _load_active(owner)
    return {
        "hardware": {
            "cuda_available": cuda["available"],
            "gpu_name": cuda.get("name"),
            "ram_total_gb": round(vm.total / (1024**3), 2),
            "ram_used_gb": round(vm.used / (1024**3), 2),
            "cache_dir": str(cache),
            "cache_size_mb": _dir_size_mb(cache),
            "e_drive_free_gb": e_free_gb,
        },
        "active": active,
        "fallbacks": {
            "assistant": "offline",
            "segmentation": "opencv_grabcut",
            "vton": "mode_b_3d",
        },
        "models": models,
    }


def set_active_model(owner: str, capability: str, model_id: str) -> dict:
    status = get_manager_status(owner)
    match = next(
        (m for m in status["models"] if m["id"] == model_id and m["capability"] == capability),
        None,
    )
    if not match:
        raise ValueError(f"Unknown model '{model_id}' for capability '{capability}'.")
    if not match["available"]:
        raise ValueError(f"Model '{model_id}' is not installed/available locally and will not be downloaded automatically.")
    active = status["active"]
    active[capability] = model_id
    _state_path(owner).write_text(json.dumps(active, indent=2), encoding="utf-8")
    return {"active": active, "selected": match}
