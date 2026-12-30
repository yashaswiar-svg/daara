"""Optional GPU segmentation adapters and CPU foreground refinement.

The offline OpenCV path is always available. Model inference is used only when
explicit weights and optional packages are installed; nothing is fabricated.
"""

import importlib.util
import os
import subprocess
from functools import lru_cache
from pathlib import Path

import cv2 as cv
import numpy as np

ROOT = Path(__file__).resolve().parents[1]


@lru_cache(maxsize=1)
def cuda_info():
    """Detect CUDA without assuming a GPU or importing heavy packages eagerly."""
    if importlib.util.find_spec("torch"):
        try:
            import torch

            if torch.cuda.is_available():
                return {
                    "available": True,
                    "name": torch.cuda.get_device_name(0),
                    "memory_mb": int(torch.cuda.get_device_properties(0).total_memory // 1024**2),
                    "backend": "torch",
                }
        except (OSError, RuntimeError):
            pass
    try:
        out = subprocess.run(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=True,
        ).stdout.strip().splitlines()[0]
        name, mem = out.rsplit(",", 1)
        return {"available": True, "name": name.strip(), "memory_mb": int(float(mem)), "backend": "nvidia-smi"}
    except (OSError, IndexError, ValueError, subprocess.SubprocessError):
        return {"available": False, "name": "", "memory_mb": 0, "backend": "cpu"}


YOLO_DEFAULTS = ("saree-yolo.pt", "yolov8n-seg.pt")

SAREE_CLASSES = (
    "full_saree",
    "upper_border",
    "lower_border",
    "pallu",
    "body",
    "motifs",
    "texture",
    "embroidery",
    "zari",
    "blouse",
    "sleeves",
    "pleats",
    "tassels",
    "background",
)


def weight_path(env, default):
    raw = os.getenv(env, "").strip()
    if raw:
        p = Path(raw).expanduser().resolve()
        return p if p.is_file() else None
    for name in (default,) if isinstance(default, str) else default:
        p = ROOT / "models" / name
        if p.is_file():
            return p
    return None


@lru_cache(maxsize=2)
def _yolo(path):
    from ultralytics import YOLO

    return YOLO(path)


def status():
    yolo = weight_path("DHAAGA_YOLO_WEIGHTS", YOLO_DEFAULTS)
    sam = weight_path("DHAAGA_SAM_WEIGHTS", "sam2-tiny.pt")
    return {
        "cuda": cuda_info(),
        "yolo_weights": str(yolo) if yolo else "",
        "yolo_kind": "generic COCO person/segmentation (not saree-part trained)" if yolo and yolo.name.startswith("yolov8n") else "configured saree weights" if yolo else "",
        "sam_weights": str(sam) if sam else "",
        "yolo_installed": importlib.util.find_spec("ultralytics") is not None,
        "sam_installed": importlib.util.find_spec("segment_anything") is not None or importlib.util.find_spec("sam2") is not None,
        "mediapipe_installed": importlib.util.find_spec("mediapipe") is not None,
        "saree_classes": list(SAREE_CLASSES),
    }


def skin_exclusion_mask(im, include_hands=False):
    """Detect likely skin/face (and optionally hand/wrist/jewellery) regions to exclude (1 = exclude).

    Uses MediaPipe Face/Hands if installed, falling back to OpenCV Haar face +
    conservative YCrCb skin-tone blobs (excluding the dominant fabric colour).
    """
    rgb = np.asarray(im.convert("RGB"))
    h, w = rgb.shape[:2]
    exclude = np.zeros((h, w), np.uint8)

    if importlib.util.find_spec("mediapipe") is not None:
        try:
            import mediapipe as mp  # type: ignore

            with mp.solutions.face_detection.FaceDetection(
                model_selection=1, min_detection_confidence=0.5
            ) as fd:
                res = fd.process(rgb)
                for det in res.detections or []:
                    bb = det.location_data.relative_bounding_box
                    x1 = max(0, int(bb.xmin * w))
                    y1 = max(0, int(bb.ymin * h))
                    x2 = min(w, int((bb.xmin + bb.width) * w))
                    y2 = min(h, int((bb.ymin + bb.height) * h))
                    exclude[y1:y2, x1:x2] = 1
        except (ImportError, RuntimeError, AttributeError):
            pass

    # Deterministic OpenCV face fallback (never fails offline).
    if not exclude.any():
        gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
        cascade_path = Path(cv.data.haarcascades) / "haarcascade_frontalface_default.xml"
        if cascade_path.is_file():
            clf = cv.CascadeClassifier(str(cascade_path))
            faces = clf.detectMultiScale(gray, scaleFactor=1.15, minNeighbors=5, minSize=(32, 32))
            for x, y, fw, fh in faces:
                exclude[max(0, y) : min(h, y + fh), max(0, x) : min(w, x + fw)] = 1

    ycrcb = cv.cvtColor(rgb, cv.COLOR_RGB2YCrCb)
    skin_ycrcb = cv.inRange(ycrcb, np.array([50, 135, 78]), np.array([255, 173, 126])) > 0
    if exclude.any():
        dilated = cv.dilate(exclude, np.ones((max(9, w // 40), max(9, w // 40)), np.uint8)) > 0
        exclude = np.logical_or(exclude > 0, np.logical_and(dilated, skin_ycrcb)).astype(np.uint8)

    if include_hands:
        # Detect compact skin-tone blobs (hands/arms) that are distinct from vivid/dark fabric.
        hsv = cv.cvtColor(rgb, cv.COLOR_RGB2HSV)
        # Human skin hue in OpenCV HSV is ~[0, 26] or [168, 180], moderate saturation [28, 175].
        skin_hsv = np.logical_and(
            np.logical_or(hsv[:, :, 0] <= 26, hsv[:, :, 0] >= 168),
            np.logical_and(hsv[:, :, 1] >= 28, hsv[:, :, 1] <= 175),
        )
        cand = np.logical_and(skin_ycrcb, skin_hsv).astype(np.uint8)
        cand = cv.morphologyEx(cand, cv.MORPH_OPEN, np.ones((5, 5), np.uint8))
        # Only keep compact/medium skin components (< 18% of image) so warm-peach sarees aren't wiped out.
        n_labels, labels, stats, _ = cv.connectedComponentsWithStats(cand)
        min_area = max(120, int(0.002 * w * h))
        max_area = int(0.18 * w * h)
        hand_mask = np.zeros((h, w), np.uint8)
        for idx in range(1, n_labels):
            area = int(stats[idx, cv.CC_STAT_AREA])
            if min_area <= area <= max_area:
                hand_mask[labels == idx] = 1
        if hand_mask.any():
            # Dilate slightly to cover adjacent bangles/rings/wrist jewellery.
            pad = max(11, min(32, w // 24))
            hand_pad = cv.dilate(hand_mask, np.ones((pad, pad), np.uint8))
            # Also exclude bright specular jewellery/bangles (white/silver/gold) immediately touching wrists.
            jewel = np.logical_and(
                hand_pad > 0,
                np.logical_or(
                    np.logical_and(hsv[:, :, 2] > 205, hsv[:, :, 1] < 55),
                    np.logical_and(hsv[:, :, 2] > 195, np.logical_and(hsv[:, :, 0] >= 15, hsv[:, :, 0] <= 35)),
                ),
            ).astype(np.uint8)
            if jewel.any():
                hand_pad = np.maximum(hand_pad, cv.dilate(jewel, np.ones((7, 7), np.uint8)))
            exclude = np.maximum(exclude, hand_pad)
    return exclude


def person_mask(im, conf=0.5):
    """COCO `person` instance mask from real YOLO weights; None if absent/none found."""
    from . import vision

    weights = weight_path("DHAAGA_YOLO_WEIGHTS", YOLO_DEFAULTS)
    if not weights or importlib.util.find_spec("ultralytics") is None:
        return None
    try:
        small = vision.scaled(im, 640)
        device = "cuda" if cuda_info()["available"] else "cpu"
        result = _yolo(str(weights)).predict(
            np.array(small), conf=conf, device=device, verbose=False
        )[0]
        names = result.names or {}
        masks = result.masks
        best = None
        for i, box in enumerate(result.boxes or []):
            label = str(names.get(int(box.cls[0]), "")).lower()
            if label != "person":
                continue
            area = float(box.xywh[0][2] * box.xywh[0][3])
            if best is None or area > best[0]:
                best = (area, i, box)
        if best is None:
            return None
        _, i, box = best
        out = np.zeros(im.size[::-1], np.uint8)
        if masks is not None and i < len(masks):
            poly = np.round(masks[i].xy[0] * (im.width / small.width, im.height / small.height)).astype("int32")
            cv.fillPoly(out, [poly], 1)
        else:
            x1, y1, x2, y2 = map(float, box.xyxy[0])
            sx, sy = im.width / small.width, im.height / small.height
            x, y, w, h = vision.asbox([x1 * sx, y1 * sy, (x2 - x1) * sx, (y2 - y1) * sy], *im.size)
            out[y : y + h, x : x + w] = 1
        fraction = float(out.mean())
        if not 0.06 < fraction < 0.94:
            return None
        return out, weights.name
    except (ImportError, OSError, RuntimeError, ValueError, IndexError):
        return None


def refine_mask(mask, lab, bg, threshold):
    """Combine threshold silhouette with GrabCut to drop background pockets."""
    h, w = mask.shape
    dist = np.linalg.norm(lab - bg, axis=2)
    sure_fg = ((mask > 0) & (dist > threshold * 1.35)).astype("uint8") * cv.GC_FGD
    sure_bg = (dist < max(10, threshold * 0.45)).astype("uint8") * cv.GC_BGD
    prob_fg = ((mask > 0) & (sure_fg == 0) & (sure_bg == 0)).astype("uint8") * cv.GC_PR_FGD
    gc_mask = sure_fg + sure_bg + prob_fg
    if cv.countNonZero(sure_fg) < 40 or cv.countNonZero(prob_fg) < 40:
        return mask
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    try:
        cv.setRNGSeed(2718)
        cv.grabCut(
            cv.cvtColor((lab * 0.7 + 60).clip(0, 255).astype("uint8"), cv.COLOR_LAB2RGB),
            gc_mask,
            None,
            bgd,
            fgd,
            3,
            cv.GC_INIT_WITH_MASK,
        )
    except cv.error:
        return mask
    refined = np.isin(gc_mask, (cv.GC_FGD, cv.GC_PR_FGD)).astype("uint8")
    area = int(refined.sum())
    if not 0.06 * w * h < area < 0.98 * w * h:
        return mask
    refined = cv.morphologyEx(refined, cv.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    return refined


def model_regions(im, layout, categories=None):
    """Run a configured YOLO segmentation model and return real boxes/masks.

    Returns None when optional weights or packages are absent, so callers use
    the deterministic OpenCV path. No confidence score is displayed unless the
    model itself was evaluated on a labelled dataset.
    """
    from . import vision

    weights = weight_path("DHAAGA_YOLO_WEIGHTS", YOLO_DEFAULTS)
    if not weights or importlib.util.find_spec("ultralytics") is None:
        return None
    try:
        small = vision.scaled(im, 1024)
        device = "cuda" if cuda_info()["available"] else "cpu"
        result = _yolo(str(weights)).predict(
            np.array(small), device=device, verbose=False
        )[0]
        names = result.names or {}
        wanted = set(categories or {"border", "pallu", "body", "texture", "work"})
        picks = {}
        masks = result.masks
        for i, box in enumerate(result.boxes or []):
            label = str(names.get(int(box.cls[0]), "")).lower()
            if label not in wanted:
                continue
            if masks is not None and i < len(masks):
                poly = masks[i].xy[0]
                x, y, w, h = cv.boundingRect(poly.astype("int32"))
                bx = vision.asbox(
                    [x * im.width / small.width, y * im.height / small.height, w * im.width / small.width, h * im.height / small.height],
                    *im.size,
                )
            else:
                x1, y1, x2, y2 = map(float, box.xyxy[0])
                bx = vision.asbox(
                    [x1 * im.width / small.width, y1 * im.height / small.height, (x2 - x1) * im.width / small.width, (y2 - y1) * im.height / small.height],
                    *im.size,
                )
            if label not in picks or bx[2] * bx[3] > picks[label]["box"][2] * picks[label]["box"][3]:
                picks[label] = {"box": bx, "state": "check"}
        if not picks:
            return None
        return layout, picks, "YOLO:" + weights.name
    except (ImportError, OSError, RuntimeError, ValueError, IndexError):
        return None


def iou_dice(pred, truth):
    """Measured overlap metrics for a binary mask pair (zero when both empty)."""
    p = pred.astype(bool)
    t = truth.astype(bool)
    inter = np.logical_and(p, t).sum()
    union = np.logical_or(p, t).sum()
    denom = p.sum() + t.sum()
    return {
        "iou": round(float(inter / union), 4) if union else 0.0,
        "dice": round(float(2 * inter / denom), 4) if denom else 0.0,
        "precision": round(float(inter / p.sum()), 4) if p.sum() else 0.0,
        "recall": round(float(inter / t.sum()), 4) if t.sum() else 0.0,
    }
