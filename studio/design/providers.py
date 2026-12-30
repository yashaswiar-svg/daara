"""Offline-first provider and model registry for Phase 9 creative generation."""

import os
from pathlib import Path

from studio import segmentation

PRESETS = (
    "zari-highlight",
    "pallu-repeat",
    "motif-scatter",
    "fabric-reweave",
    "palette-transfer",
)

REGISTRY = (
    {
        "id": "offline-generative",
        "name": "Offline generative presets",
        "provider": "local-opencv",
        "kind": "generation",
        "licence": "Apache-2.0 (OpenCV) + project code",
        "status": "available",
        "offline": True,
        "requires_download": False,
        "requires_key": False,
        "presets": list(PRESETS),
    },
    {
        "id": "offline-opencv-lab",
        "name": "OpenCV foreground + LAB scoring",
        "provider": "local-opencv",
        "kind": "analysis",
        "licence": "Apache-2.0 (OpenCV)",
        "status": "available",
        "offline": True,
        "requires_download": False,
        "requires_key": False,
        "presets": [],
    },
    {
        "id": "yolov8n-seg-coco",
        "name": "YOLOv8n-seg (generic COCO person)",
        "provider": "local-ultralytics",
        "kind": "segmentation",
        "licence": "AGPL-3.0 (Ultralytics)",
        "status": "check",
        "offline": True,
        "requires_download": False,
        "requires_key": False,
        "presets": [],
    },
    {
        "id": "comfyui-local",
        "name": "ComfyUI local server",
        "provider": "comfyui",
        "kind": "generation",
        "licence": "User-supplied models",
        "status": "check",
        "offline": True,
        "requires_download": False,
        "requires_key": False,
        "requires_config": "DHAAGA_COMFYUI_URL",
        "presets": [],
    },
    {
        "id": "openai-images",
        "name": "OpenAI Images",
        "provider": "openai",
        "kind": "generation",
        "licence": "Commercial API terms",
        "status": "disabled",
        "offline": False,
        "requires_download": False,
        "requires_key": True,
        "requires_config": "DHAAGA_OPENAI_KEY + DHAAGA_ENABLE_EXTERNAL_AI=1",
        "presets": [],
    },
    {
        "id": "replicate",
        "name": "Replicate",
        "provider": "replicate",
        "kind": "generation",
        "licence": "Commercial API terms",
        "status": "disabled",
        "offline": False,
        "requires_download": False,
        "requires_key": True,
        "requires_config": "DHAAGA_REPLICATE_TOKEN + DHAAGA_ENABLE_EXTERNAL_AI=1",
        "presets": [],
    },
)


def external_enabled():
    return os.getenv("DHAAGA_ENABLE_EXTERNAL_AI", "").strip() == "1"


def catalog():
    info = segmentation.status()
    yolo = str(info.get("yolo_weights") or "")
    comfy = os.getenv("DHAAGA_COMFYUI_URL", "").strip()
    models = []
    for item in REGISTRY:
        row = dict(item)
        if row["id"] == "yolov8n-seg-coco":
            exists = bool(yolo) and Path(yolo).is_file()
            row["status"] = "available" if exists else "needs_weights"
            row["weights"] = yolo if exists else ""
            row["yolo_kind"] = info.get("yolo_kind") or ""
        elif row["id"] == "comfyui-local":
            row["status"] = "available" if comfy else "needs_config"
            row["endpoint"] = comfy if comfy else ""
        elif not row["offline"]:
            row["status"] = "disabled" if not external_enabled() else "needs_key"
        models.append(row)
    return {
        "external_enabled": external_enabled(),
        "presets": list(PRESETS),
        "models": models,
        "active_model": "offline-generative",
    }


def resolve(model_id):
    for item in catalog()["models"]:
        if item["id"] == model_id:
            if item["status"] != "available":
                hint = item.get("requires_config") or "Review this model's configuration before use."
                raise ValueError(f"Model '{model_id}' is {item['status']}. {hint}")
            return item
    raise ValueError("Choose a registered model.")
