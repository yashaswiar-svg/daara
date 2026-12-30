"""Phase 10.24.1: Automatic saree photograph input classification."""

import cv2 as cv
import numpy as np
from PIL import Image

from . import segmentation, vision

INPUT_TYPES = (
    "flat_lay",
    "folded",
    "draped",
    "catalogue",
    "worn",
    "closeup",
    "multi_product",
    "unsupported",
)


def classify_input(im: Image.Image, layout_hint: str = "auto") -> dict:
    """Classify a saree photograph into one of 8 input types with honest heuristics."""
    rgb = np.asarray(vision.scaled(im, 640).convert("RGB"), dtype=np.uint8)
    h, w = rgb.shape[:2]
    gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)

    # Check person count via YOLO if available
    person_count = 0
    weights = segmentation.weight_path("DHAAGA_YOLO_WEIGHTS", segmentation.YOLO_DEFAULTS)
    if weights:
        try:
            device = "cuda" if segmentation.cuda_info()["available"] else "cpu"
            res = segmentation._yolo(str(weights)).predict(rgb, conf=0.45, device=device, verbose=False)[0]
            names = res.names or {}
            person_count = sum(
                1 for b in (res.boxes or []) if str(names.get(int(b.cls[0]), "")).lower() == "person"
            )
        except Exception:
            pass

    if layout_hint in INPUT_TYPES:
        kind = layout_hint
    elif person_count > 1:
        kind = "multi_product"
    elif person_count == 1:
        kind = "worn"
    else:
        # Check foreground coverage & texture density
        lab = cv.cvtColor(rgb, cv.COLOR_RGB2LAB).astype(np.float32)
        rim = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
        bg = np.median(rim, axis=0)
        scatter = np.linalg.norm(rim - bg, axis=1)
        fg = (np.linalg.norm(lab - bg, axis=2) > max(18.0, float(np.percentile(scatter, 70)) * 1.4)).mean()
        edges = float(np.mean(np.abs(cv.Laplacian(gray, cv.CV_32F))))
        if fg > 0.88 and edges > 14.0:
            kind = "closeup"
        elif w > h * 1.15:
            kind = "flat_lay"
        elif fg < 0.45:
            kind = "folded"
        else:
            kind = "catalogue"

    pipeline = "mode_b_draped_ref" if kind in ("flat_lay", "folded", "closeup") else "direct_saree_vton"
    return {
        "input_type": kind,
        "supported_types": list(INPUT_TYPES),
        "person_count": person_count,
        "recommended_pipeline": pipeline,
    }
