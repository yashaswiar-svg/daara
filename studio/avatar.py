"""Local-first personalised avatar profile, face landmarking, and skin-tone matching."""

import importlib.util
import json
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image

from . import store, tailor

TONE_HEX = ("#edc9a5", "#daaa82", "#c18d66", "#975f42", "#653e2e")
HAIRSTYLES = ("bun", "braid", "loose", "bob")


def _tone_lab(hex_code: str) -> np.ndarray:
    rgb = np.uint8([[[int(hex_code[i : i + 2], 16) for i in (1, 3, 5)]]])
    return cv.cvtColor(rgb, cv.COLOR_RGB2Lab).astype(np.float32)[0, 0]


def estimate_face_and_tone(im: Image.Image) -> dict:
    """Detect face locally (MediaPipe or OpenCV Haar) and match natural skin tone."""
    rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
    h, w = rgb.shape[:2]
    face_box = None
    backend = "center-fallback"

    if importlib.util.find_spec("mediapipe") is not None:
        try:
            import mediapipe as mp  # type: ignore

            with mp.solutions.face_detection.FaceDetection(
                model_selection=0, min_detection_confidence=0.5
            ) as fd:
                res = fd.process(rgb)
                if res.detections:
                    bb = res.detections[0].location_data.relative_bounding_box
                    face_box = [
                        max(0, int(bb.xmin * w)),
                        max(0, int(bb.ymin * h)),
                        max(16, int(bb.width * w)),
                        max(16, int(bb.height * h)),
                    ]
                    backend = "mediapipe"
        except (ImportError, RuntimeError, AttributeError):
            pass

    if face_box is None:
        gray = cv.cvtColor(rgb, cv.COLOR_RGB2GRAY)
        cascade = Path(cv.data.haarcascades) / "haarcascade_frontalface_default.xml"
        if cascade.is_file():
            faces = cv.CascadeClassifier(str(cascade)).detectMultiScale(
                gray, scaleFactor=1.1, minNeighbors=4, minSize=(36, 36)
            )
            if len(faces):
                x, y, fw, fh = max(faces, key=lambda r: r[2] * r[3])
                face_box = [int(x), int(y), int(fw), int(fh)]
                backend = "opencv-haar"

    if face_box is None:
        face_box = [w // 4, h // 5, w // 2, h // 2]

    x, y, fw, fh = face_box
    cx1, cy1 = min(w - 1, x + int(fw * 0.25)), min(h - 1, y + int(fh * 0.35))
    cx2, cy2 = min(w, x + int(fw * 0.75)), min(h, y + int(fh * 0.72))
    patch = rgb[cy1:cy2, cx1:cx2]
    if patch.size == 0:
        patch = rgb
    mean_rgb = np.median(patch.reshape(-1, 3), axis=0).astype(np.uint8)
    sample_lab = cv.cvtColor(mean_rgb.reshape(1, 1, 3), cv.COLOR_RGB2Lab).astype(np.float32)[0, 0]

    best_idx = min(
        range(len(TONE_HEX)),
        key=lambda idx: float(np.linalg.norm(_tone_lab(TONE_HEX[idx]) - sample_lab)),
    )
    return {
        "face_box": face_box,
        "backend": backend,
        "tone_index": best_idx,
        "tone_hex": TONE_HEX[best_idx],
        "sampled_hex": "#%02x%02x%02x" % tuple(int(c) for c in mean_rgb),
        "local_only": True,
        "note": "Approximate facial skin-tone and fit preview; processed locally.",
    }


def _profile_path() -> Path:
    root = store.owner_root()
    root.mkdir(parents=True, exist_ok=True)
    return root / "avatar_profile.json"


def default_profile() -> dict:
    return {
        **tailor.clean_fit({}),
        "tone": 2,
        "hairstyle": "bun",
        "consent_external": False,
        "note": "Reconstructed body shape and fit are approximate.",
    }


def load_profile() -> dict:
    p = _profile_path()
    if not p.is_file():
        return default_profile()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        return {**default_profile(), **data}
    except (ValueError, OSError):
        return default_profile()


def save_profile(payload: dict) -> dict:
    fit = tailor.clean_fit(payload)
    try:
        tone = max(0, min(4, int(payload.get("tone", 2))))
    except (TypeError, ValueError):
        tone = 2
    hair = str(payload.get("hairstyle", "bun")).strip().lower()
    if hair not in HAIRSTYLES:
        hair = "bun"
    prof = {
        **fit,
        "tone": tone,
        "hairstyle": hair,
        "consent_external": bool(payload.get("consent_external", False)),
        "note": "Reconstructed body shape and fit are approximate.",
    }
    _profile_path().write_text(json.dumps(prof, indent=2), encoding="utf-8")
    return prof


def reset_profile() -> dict:
    p = _profile_path()
    if p.is_file():
        p.unlink()
    return default_profile()
