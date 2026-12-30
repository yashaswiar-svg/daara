"""Phase 10.25 & 10.26: Adult fashion model library, pose registry, and Mode D framing guide."""

from __future__ import annotations

import io
import json
import uuid
from pathlib import Path

from PIL import Image

from . import store, vton

POSES: list[dict] = [
    {"id": "front", "label": "Front Standing", "rigged_3d_supported": True, "ai_note": "Preserves source photograph pose."},
    {"id": "three_quarter", "label": "Three-Quarter Catalogue", "rigged_3d_supported": True, "ai_note": "Preserves source photograph pose."},
    {"id": "side", "label": "Side Profile", "rigged_3d_supported": True, "ai_note": "Preserves source photograph pose."},
    {"id": "back", "label": "Back Pallu View", "rigged_3d_supported": True, "ai_note": "Requires back-facing reference photograph."},
    {"id": "traditional", "label": "Traditional Greeting", "rigged_3d_supported": True, "ai_note": "Preserves source photograph pose."},
    {"id": "relaxed", "label": "Relaxed Standing", "rigged_3d_supported": True, "ai_note": "Preserves source photograph pose."},
    {"id": "walking", "label": "Runway Walk", "rigged_3d_supported": True, "ai_note": "Available in Mode B 3D animation."},
    {"id": "wedding", "label": "Wedding Editorial", "rigged_3d_supported": True, "ai_note": "Preserves source photograph pose."},
]

PROFILE_TEMPLATES: list[dict] = [
    {
        "id": "neutral_synthetic",
        "name": "Ananya (Neutral Synthetic)",
        "source_type": "synthetic",
        "height_cm": 165,
        "measurements": {"chest": 88, "waist": 72, "hips": 96},
        "skin_tone": "Medium warm",
        "hairstyle": "Low bun",
        "age_group": "Adult (25-35)",
        "style": "Neutral studio",
        "sample_rel": "samples/Model_Neutral.png",
    },
    {
        "id": "petite_classic",
        "name": "Meera (Petite Classic)",
        "source_type": "real_or_permitted",
        "height_cm": 156,
        "measurements": None,
        "skin_tone": "Light warm",
        "hairstyle": "Traditional braid",
        "age_group": "Adult (22-32)",
        "style": "Traditional",
        "sample_rel": None,
    },
    {
        "id": "tall_runway",
        "name": "Kavya (Tall Runway)",
        "source_type": "real_or_permitted",
        "height_cm": 175,
        "measurements": None,
        "skin_tone": "Rich medium",
        "hairstyle": "Open waves",
        "age_group": "Adult (24-34)",
        "style": "Modern editorial",
        "sample_rel": None,
    },
    {
        "id": "curvy_grace",
        "name": "Divya (Curvy Grace)",
        "source_type": "real_or_permitted",
        "height_cm": 163,
        "measurements": None,
        "skin_tone": "Deep warm",
        "hairstyle": "Classic bun with flowers",
        "age_group": "Adult (28-38)",
        "style": "Festive traditional",
        "sample_rel": None,
    },
    {
        "id": "mature_elegant",
        "name": "Lakshmi (Mature Elegant)",
        "source_type": "real_or_permitted",
        "height_cm": 162,
        "measurements": None,
        "skin_tone": "Medium olive",
        "hairstyle": "Neat chignon",
        "age_group": "Adult (45-55)",
        "style": "Heritage silk",
        "sample_rel": None,
    },
    {
        "id": "modern_editorial",
        "name": "Rhea (Modern Editorial)",
        "source_type": "real_or_permitted",
        "height_cm": 170,
        "measurements": None,
        "skin_tone": "Golden tan",
        "hairstyle": "Sleek ponytail",
        "age_group": "Adult (25-35)",
        "style": "Contemporary",
        "sample_rel": None,
    },
]


def _owner_dir(owner: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in (owner or "local"))[:48] or "local"
    d = store.DATA / "owners" / safe / "models"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _state_path(owner: str) -> Path:
    return _owner_dir(owner) / "state.json"


def _load_state(owner: str) -> dict:
    p = _state_path(owner)
    if p.is_file():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"default_id": "neutral_synthetic", "favourites": [], "history": [], "custom": []}


def _save_state(owner: str, state: dict) -> dict:
    p = _state_path(owner)
    p.write_text(json.dumps(state, indent=2), encoding="utf-8")
    return state


def list_models(owner: str = "local") -> dict:
    state = _load_state(owner)
    profiles = []
    for tpl in PROFILE_TEMPLATES:
        rel = tpl.get("sample_rel")
        path = (store.ROOT / rel) if rel else None
        available = bool(path and path.is_file())
        profiles.append({
            **{k: v for k, v in tpl.items() if k != "sample_rel"},
            "available": available,
            "is_favourite": tpl["id"] in state.get("favourites", []),
            "note": None if available else "Awaiting permitted full-body reference photograph.",
        })
    custom = []
    for c in state.get("custom", []):
        cpath = _owner_dir(owner) / c["file"]
        if cpath.is_file():
            custom.append({**c, "available": True, "is_favourite": c["id"] in state.get("favourites", [])})
    return {
        "default_id": state.get("default_id", "neutral_synthetic"),
        "favourites": state.get("favourites", []),
        "history": state.get("history", [])[:12],
        "profiles": profiles,
        "custom": custom,
        "poses": POSES,
    }


def upload_custom_model(owner: str, name: str, raw: bytes) -> dict:
    with Image.open(io.BytesIO(raw)) as im:
        val = vton.validate_person_photo(im)
        mid = f"custom_{uuid.uuid4().hex[:10]}"
        fname = f"{mid}.png"
        im.convert("RGB").save(_owner_dir(owner) / fname, "PNG")
    state = _load_state(owner)
    entry = {
        "id": mid,
        "name": (name or "Custom Model").strip()[:64],
        "source_type": "user_uploaded",
        "file": fname,
        "validation": val,
    }
    state.setdefault("custom", []).append(entry)
    state["history"] = [mid] + [x for x in state.get("history", []) if x != mid]
    _save_state(owner, state)
    return entry


def toggle_favourite(owner: str, model_id: str) -> dict:
    state = _load_state(owner)
    favs = list(state.get("favourites", []))
    if model_id in favs:
        favs.remove(model_id)
    else:
        favs.append(model_id)
    state["favourites"] = favs
    return _save_state(owner, state)


def record_history(owner: str, model_id: str) -> dict:
    state = _load_state(owner)
    state["history"] = [model_id] + [x for x in state.get("history", []) if x != model_id]
    state["history"] = state["history"][:12]
    return _save_state(owner, state)


def reset_default(owner: str) -> dict:
    state = _load_state(owner)
    state["default_id"] = "neutral_synthetic"
    return _save_state(owner, state)


def delete_custom_model(owner: str, model_id: str) -> bool:
    state = _load_state(owner)
    kept = []
    deleted = False
    for c in state.get("custom", []):
        if c["id"] == model_id:
            fpath = _owner_dir(owner) / c["file"]
            if fpath.is_file():
                fpath.unlink()
            deleted = True
        else:
            kept.append(c)
    if deleted:
        state["custom"] = kept
        state["favourites"] = [x for x in state.get("favourites", []) if x != model_id]
        state["history"] = [x for x in state.get("history", []) if x != model_id]
        if state.get("default_id") == model_id:
            state["default_id"] = "neutral_synthetic"
        _save_state(owner, state)
    return deleted


def resolve_model_photo(owner: str, model_id: str) -> Path | None:
    for tpl in PROFILE_TEMPLATES:
        if tpl["id"] == model_id and tpl.get("sample_rel"):
            p = store.ROOT / tpl["sample_rel"]
            return p if p.is_file() else None
    state = _load_state(owner)
    for c in state.get("custom", []):
        if c["id"] == model_id:
            p = _owner_dir(owner) / c["file"]
            return p if p.is_file() else None
    return None


def framing_guide() -> dict:
    return {
        "title": "Personal Try-On Photo Framing Guide",
        "requirements": [
            "Stand upright facing the camera in a vertical (portrait) photograph.",
            "Ensure shoulders, waist, hips, and feet are clearly visible.",
            "Use even, bright indoor or daylight illumination (avoid harsh shadows).",
            "Keep only one person in the frame against a plain background.",
            "Avoid close-up face crops, heavy motion blur, or seated poses.",
        ],
        "privacy_notice": (
            "Personal photographs are processed locally by default, never logged, "
            "and temporary files are deleted automatically after processing."
        ),
        "fit_disclaimer": "Virtual try-on and 3D body fitting previews are approximate.",
    }
