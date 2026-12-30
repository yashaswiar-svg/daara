"""Offline deterministic generative presets confined to a selection mask."""

import base64
import io

import cv2 as cv
import numpy as np
from PIL import Image

from studio import store, vision as cvision
from studio.design import db, masks, selection, versions as v

PRESETS = frozenset(
    {"zari-highlight", "pallu-repeat", "motif-scatter", "fabric-reweave", "palette-transfer"}
)
PARTS = ("pallu", "border", "body", "texture", "work", "full")


def _number(value, name, low, high, default):
    if value is None:
        return float(default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number.")
    value = float(value)
    if not np.isfinite(value) or value < low or value > high:
        raise ValueError(f"{name} must be between {low} and {high}.")
    return value


def _part(value):
    if value is None:
        return None
    if value not in PARTS:
        raise ValueError("Choose a supported saree part as the texture source.")
    return value


def _load(pid, vid, feather):
    with db.connect() as conn:
        owner, project, version = selection._load(conn, pid, vid)
    im, _ = v._decode(v._version_bytes(version))
    base = np.asarray(im.convert("RGB"), dtype=np.uint8)
    with db.connect() as conn:
        row = selection._session(conn, vid, owner)
        entries, cursor, _, _ = selection._history(row)
        if entries:
            mask = masks.from_png(
                base64.b64decode(entries[cursor]["mask"]),
                (version["width"], version["height"]),
            )
        else:
            mask, _ = selection._initial_mask(version, owner)
    binary = (mask > 0).astype(np.uint8)
    if not binary.any():
        raise ValueError("Select a region before running a generative preset.")
    return project, base, binary, masks.feather_alpha(binary, feather) * binary


def _crop(project, part):
    if not part:
        return None
    doc = store.read(project["origin_photo_id"])
    info = doc.get("parts", {}).get(part, {})
    box = info.get("box")
    if not box:
        return None
    root = store.directory(project["origin_photo_id"])
    originals = sorted(root.glob("original.*"))
    if len(originals) != 1:
        return None
    with Image.open(originals[0]) as src:
        rgb = np.asarray(src.convert("RGB"), dtype=np.uint8)
    x, y, w, h = cvision.asbox(box, rgb.shape[1], rgb.shape[0])
    patch = rgb[y : y + h, x : x + w]
    return patch if patch.shape[0] >= 16 and patch.shape[1] >= 16 else None


def _first_crop(project, parts):
    for part in parts:
        patch = _crop(project, part)
        if patch is not None:
            return part, patch
    return None, None


def _tile(patch, width, height):
    h, w = patch.shape[:2]
    rows, cols = max(1, int(np.ceil(height / h))), max(1, int(np.ceil(width / w)))
    pieces = []
    for r in range(rows):
        line = []
        for c in range(cols):
            tile = patch[::-1, ::-1] if (r + c) % 2 else patch
            line.append(tile)
        pieces.append(np.concatenate(line, axis=1))
    return np.concatenate(pieces, axis=0)[:height, :width]


def _zari_highlight(base, binary, strength, params):
    lab = cv.cvtColor(base, cv.COLOR_RGB2LAB).astype(np.float32)
    src = base.astype(np.float32)
    warm = np.clip((lab[:, :, 2] - 128) / 55.0, 0, 1) * np.clip((lab[:, :, 0] - 95) / 130.0, 0, 1)
    detail = src - cv.GaussianBlur(base, (0, 0), 1.4).astype(np.float32)
    boost = 0.85 * detail + warm[:, :, None] * np.array([22.0, 16.0, -4.0], np.float32)
    return src + strength * boost, {"warmth_weight": round(float(warm[binary > 0].mean()), 4)}


def _pallu_repeat(project, base, binary, strength, params):
    x, y, w, h = cv.boundingRect(binary)
    part, patch = _first_crop(project, [params.get("source_part") or "pallu", "pallu", "body"])
    if patch is None:
        raise ValueError("No usable source crop is available for this preset.")
    tiled = _tile(patch, w, h).astype(np.float32)
    out = base.astype(np.float32).copy()
    out[y : y + h, x : x + w] = (
        out[y : y + h, x : x + w] * (1 - strength) + tiled * strength
    )
    return out, {"source_part": part, "box": [x, y, w, h]}


def _motif_scatter(project, base, binary, strength, params):
    x, y, w, h = cv.boundingRect(binary)
    part, patch = _first_crop(project, [params.get("source_part") or "work", "work", "border", "pallu"])
    if patch is None:
        raise ValueError("No usable motif crop is available for this preset.")
    seed = int(_number(params.get("seed"), "seed", 0, 2**31 - 1, 2718))
    rng = np.random.default_rng(seed)
    count = int(_number(params.get("count"), "count", 1, 60, 18))
    size = int(_number(params.get("size"), "size", 16, 220, max(24, min(120, min(w, h) // 5))))
    motif = cv.resize(patch, (size, size), interpolation=cv.INTER_AREA).astype(np.float32)
    out = base.astype(np.float32)
    placed = 0
    for _ in range(count * 3):
        if placed >= count:
            break
        px = int(rng.integers(max(0, x - size // 2), max(1, x + w - size // 2)))
        py = int(rng.integers(max(0, y - size // 2), max(1, y + h - size // 2)))
        x1, y1 = max(0, px), max(0, py)
        x2, y2 = min(base.shape[1], px + size), min(base.shape[0], py + size)
        mx1, my1 = x1 - px, y1 - py
        mx2, my2 = mx1 + (x2 - x1), my1 + (y2 - y1)
        region = binary[y1:y2, x1:x2]
        if region.size == 0 or region.mean() < 0.75:
            continue
        piece = motif[my1:my2, mx1:mx2]
        out[y1:y2, x1:x2] = out[y1:y2, x1:x2] * (1 - strength) + piece * strength
        placed += 1
    return out, {"source_part": part, "seed": seed, "placed": placed}


def _fabric_reweave(project, base, binary, strength, params):
    x, y, w, h = cv.boundingRect(binary)
    part, patch = _first_crop(project, [params.get("source_part") or "body", "body", "pallu"])
    if patch is None:
        raise ValueError("No usable fabric crop is available for this preset.")
    tex = _tile(patch, w, h).astype(np.float32)
    src = base.astype(np.float32)
    low = cv.GaussianBlur(src, (0, 0), 7.0)
    tex_high = tex - cv.GaussianBlur(tex, (0, 0), 7.0)
    out = src.copy()
    target = low[y : y + h, x : x + w] + strength * tex_high
    out[y : y + h, x : x + w] = target
    return out, {"source_part": part, "box": [x, y, w, h]}


def _palette_transfer(project, base, binary, strength, params):
    part, patch = _first_crop(project, [params.get("source_part") or "border", "border", "pallu", "body"])
    if patch is None:
        raise ValueError("No usable colour source crop is available for this preset.")
    lab = cv.cvtColor(base, cv.COLOR_RGB2LAB).astype(np.float32)
    ref = cv.cvtColor(patch, cv.COLOR_RGB2LAB).astype(np.float32).reshape(-1, 3)
    ref_mean, ref_std = ref.mean(axis=0), np.maximum(ref.std(axis=0), 6.0)
    sample = lab[binary > 0]
    cur_mean, cur_std = sample.mean(axis=0), np.maximum(sample.std(axis=0), 6.0)
    mapped = np.clip((lab - cur_mean) * (ref_std / cur_std) + ref_mean, 0, 255).astype(np.uint8)
    mapped = cv.cvtColor(mapped, cv.COLOR_LAB2RGB).astype(np.float32)
    out = base.astype(np.float32) * (1 - strength) + mapped * strength
    return out, {"source_part": part, "lab_mean": [round(float(x), 1) for x in ref_mean]}


def _render(preset, project, base, binary, strength, params):
    if preset == "zari-highlight":
        return _zari_highlight(base, binary, strength, params)
    if preset == "pallu-repeat":
        return _pallu_repeat(project, base, binary, strength, params)
    if preset == "motif-scatter":
        return _motif_scatter(project, base, binary, strength, params)
    if preset == "fabric-reweave":
        return _fabric_reweave(project, base, binary, strength, params)
    return _palette_transfer(project, base, binary, strength, params)


def run(project_id, parent_version_id, preset, params=None, progress=None, cancelled=None):
    if preset not in PRESETS:
        raise ValueError("Choose a supported generative preset.")
    params = params if isinstance(params, dict) else {}
    strength = _number(params.get("strength"), "strength", 0.05, 1.0, 0.7)
    feather = _number(params.get("feather"), "feather", 0, masks.MAX_FEATHER, 0)
    _part(params.get("source_part"))
    project, base, binary, alpha = _load(project_id, parent_version_id, feather)
    if progress:
        progress(0.2)
    if cancelled and cancelled():
        raise InterruptedError("Generation cancelled.")
    out, used = _render(preset, project, base, binary, strength, params)
    if progress:
        progress(0.65)
    if cancelled and cancelled():
        raise InterruptedError("Generation cancelled.")
    result = np.clip(
        base.astype(np.float32) * (1 - alpha[:, :, None]) + out * alpha[:, :, None], 0, 255
    ).astype(np.uint8)
    result[binary == 0] = base[binary == 0]
    buf = io.BytesIO()
    Image.fromarray(result, "RGB").save(buf, "PNG", compress_level=3)
    used.update({"preset": preset, "strength": strength, "feather": int(round(feather))})
    version = v.add_version(
        project_id,
        parent_version_id=parent_version_id,
        label=(preset.replace("-", " ").title() + " · " + f"{strength:.2f}")[:96],
        image_bytes=buf.getvalue(),
        mask_bytes=masks.to_png(binary),
        selected_region={"preset": preset, "source": "selection mask"},
        editing_params=used,
        ai_model="offline-generative",
    )
    if progress:
        progress(1.0)
    return version
