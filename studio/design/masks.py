"""Deterministic selection masks for the Phase 9 creative workspace."""

import io
import math

import cv2 as cv
import numpy as np
from PIL import Image

from studio import segmentation, store, vision as cvision

TOOLS = frozenset(
    {"rectangle", "brush", "lasso", "eraser", "invert", "clear", "component", "undo", "redo"}
)
COMPONENTS = frozenset(
    {"saree", "border", "pallu", "body", "embroidery", "zari", "blouse", "background", "full"}
)
MAX_POINTS = 2000
MAX_RADIUS = 200
MAX_FEATHER = 25
HISTORY_LIMIT = 20
PART_COMPONENTS = {
    "border": "border",
    "pallu": "pallu",
    "body": "body",
    "embroidery": "work",
    "zari": "work",
}


def blank(size):
    return np.zeros((size[1], size[0]), np.uint8)


def to_png(mask):
    out = io.BytesIO()
    Image.fromarray((np.asarray(mask) > 0).astype(np.uint8) * 255, "L").save(
        out, "PNG", compress_level=3
    )
    return out.getvalue()


def from_png(raw, expected=None):
    try:
        with Image.open(io.BytesIO(raw)) as src:
            if src.format != "PNG":
                raise ValueError("Selection mask must be a PNG.")
            im = src.convert("L")
            if expected and im.size != expected:
                raise ValueError("Selection mask dimensions must match the original photo.")
            return (np.asarray(im) > 127).astype(np.uint8)
    except (OSError, ValueError) as exc:
        raise ValueError("Invalid selection mask.") from exc


def feather_alpha(mask, radius):
    binary = (np.asarray(mask) > 0).astype(np.float32)
    radius = _number(radius, "feather", 0, MAX_FEATHER)
    if radius <= 0 or not binary.any():
        return binary
    k = 2 * int(round(radius)) + 1
    soft = cv.GaussianBlur(binary, (k, k), 0)
    return np.clip(soft * binary, 0.0, 1.0)


def _number(value, name, low, high, default=None):
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number.")
    value = float(value)
    if not math.isfinite(value) or value < low or value > high:
        raise ValueError(f"{name} must be between {low} and {high}.")
    return value


def _point(value, size):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError("Each point must be an [x, y] pair.")
    x = _number(value[0], "x", -10000, 10000)
    y = _number(value[1], "y", -10000, 10000)
    return (
        max(0, min(size[0] - 1, int(round(x)))),
        max(0, min(size[1] - 1, int(round(y)))),
    )


def _points(values, size, minimum=1):
    if not isinstance(values, list) or len(values) < minimum or len(values) > MAX_POINTS:
        raise ValueError(f"Provide between {minimum} and {MAX_POINTS} points.")
    return [_point(item, size) for item in values]


def _box(value, size):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        raise ValueError("Provide a rectangle as [x, y, width, height].")
    x = _number(value[0], "x", -10000, 10000)
    y = _number(value[1], "y", -10000, 10000)
    w = _number(value[2], "width", 1, 10000)
    h = _number(value[3], "height", 1, 10000)
    x1 = max(0, min(size[0] - 1, int(round(x))))
    y1 = max(0, min(size[1] - 1, int(round(y))))
    x2 = max(0, min(size[0] - 1, int(round(x + w)) - 1))
    y2 = max(0, min(size[1] - 1, int(round(y + h)) - 1))
    if x2 <= x1 or y2 <= y1:
        raise ValueError("Rectangle lies outside the photo.")
    return x1, y1, x2, y2


def _foreground_and_person(photo_id, size, need_person=False):
    root = store.directory(photo_id)
    doc = store.read(photo_id)
    fg = blank(size)
    fg_path = root / "foreground.png"
    if fg_path.is_file():
        with Image.open(fg_path) as src:
            alpha = np.asarray(src.convert("RGBA"))[:, :, 3]
            if alpha.shape == (size[1], size[0]):
                fg = (alpha > 127).astype(np.uint8)
    person = None
    person_source = ""
    if need_person:
        with Image.open(root / ("original." + doc["ext"])) as src:
            original = src.convert("RGB")
        person_result = segmentation.person_mask(original)
        if person_result:
            pmask, person_source = person_result
            if pmask.shape == (size[1], size[0]):
                person = (pmask > 0).astype(np.uint8)
    return doc, fg, person, person_source


def component_mask(component, photo_id, size):
    if component not in COMPONENTS:
        raise ValueError("Choose a supported saree component.")
    doc, fg, person, person_source = _foreground_and_person(
        photo_id, size, need_person=component in {"blouse", "background", "saree"}
    )
    area = size[0] * size[1]
    hint = ""
    heuristic = False
    if component == "full":
        mask = np.ones((size[1], size[0]), np.uint8)
        region = {"component": "full", "source": "entire photo", "heuristic": False}
    elif component == "saree":
        mask = fg.copy()
        region = {
            "component": "saree",
            "source": "foreground.png alpha (local colour/person silhouette)",
            "heuristic": True,
            "person_weights": person_source or None,
        }
        hint = "Estimated silhouette from local vision, not a human-traced mask."
        heuristic = True
    elif component == "background":
        occupied = np.maximum(fg, person) if person is not None else fg
        mask = (1 - occupied).astype(np.uint8)
        region = {
            "component": "background",
            "source": "inverse foreground.png alpha" + (" + COCO person mask" if person is not None else ""),
            "heuristic": True,
            "person_weights": person_source or None,
        }
        hint = "Inverse of the estimated saree/person silhouette."
        heuristic = True
    elif component == "blouse":
        if person is None:
            mask = blank(size)
            hint = "COCO person segmentation is unavailable; draw the blouse region manually."
        else:
            upper = np.zeros((size[1], size[0]), np.uint8)
            upper[: int(size[1] * 0.65), :] = 1
            mask = person * (1 - fg) * upper
            hint = "Approximate upper-body person area outside the saree silhouette."
        region = {
            "component": "blouse",
            "source": "COCO person mask minus foreground.png alpha, upper 65%" if person is not None else "unavailable",
            "heuristic": True,
            "person_weights": person_source or None,
        }
        heuristic = True
    else:
        part = PART_COMPONENTS[component]
        info = doc.get("parts", {}).get(part, {})
        box = info.get("box")
        if not box:
            mask = blank(size)
            hint = f"No confirmed {info.get('label', part)} region in this photo; draw it manually."
        else:
            x, y, w, h = cvision.asbox(box, *size)
            part_mask = np.zeros((size[1], size[0]), np.uint8)
            part_mask[y : y + h, x : x + w] = 1
            mask = part_mask * fg
            if component == "zari":
                with Image.open(store.directory(photo_id) / ("original." + doc["ext"])) as src:
                    rgb = np.asarray(src.convert("RGB"))[y : y + h, x : x + w]
                lab = cv.cvtColor(rgb, cv.COLOR_RGB2LAB).astype(np.float32)
                bright = lab[:, :, 0] > np.percentile(lab[:, :, 0], 72)
                chroma = np.linalg.norm(lab[:, :, 1:] - 128, axis=2)
                ornate = (bright | (chroma > np.percentile(chroma, 78))).astype(np.uint8)
                target = np.zeros((size[1], size[0]), np.uint8)
                target[y : y + h, x : x + w] = ornate
                mask = mask * target
                heuristic = True
                hint = "Bright/high-chroma pixels inside the ornament box; not a metallic-thread certificate."
        region = {
            "component": component,
            "part": part,
            "source": "manifest.json part box ∩ foreground.png alpha" + (" + bright/chroma heuristic" if heuristic else ""),
            "box": list(box) if box else None,
            "heuristic": heuristic,
        }
    selected = int(mask.sum())
    region["selected_pixels"] = selected
    region["fraction"] = round(selected / area, 4)
    return mask, region, hint


def apply_tool(current, tool, geometry, photo_id, size):
    if tool not in TOOLS or tool in {"undo", "redo"}:
        raise ValueError("Choose a supported selection tool.")
    geometry = geometry if isinstance(geometry, dict) else {}
    mask = current.copy()
    region = None
    hint = ""
    if tool == "rectangle":
        x1, y1, x2, y2 = _box(geometry.get("box"), size)
        cv.rectangle(mask, (x1, y1), (x2, y2), 1, -1)
        region = {"tool": tool, "box": [x1, y1, x2 - x1 + 1, y2 - y1 + 1]}
    elif tool in ("brush", "eraser"):
        radius = int(round(_number(geometry.get("radius", 12), "radius", 1, MAX_RADIUS)))
        points = _points(geometry.get("points"), size)
        colour = 1 if tool == "brush" else 0
        if len(points) == 1:
            cv.circle(mask, points[0], radius, colour, -1)
        else:
            for a, b in zip(points, points[1:]):
                cv.line(mask, a, b, colour, 2 * radius)
            cv.circle(mask, points[-1], radius, colour, -1)
        region = {"tool": tool, "radius": radius, "strokes": len(points)}
    elif tool == "lasso":
        polygon = _points(geometry.get("polygon"), size, minimum=3)
        cv.fillPoly(mask, [np.array(polygon, np.int32)], 1)
        region = {"tool": tool, "vertices": len(polygon)}
    elif tool == "invert":
        mask = (1 - mask).astype(np.uint8)
        region = {"tool": tool}
    elif tool == "clear":
        mask = blank(size)
        region = {"tool": tool}
    elif tool == "component":
        component = geometry.get("component")
        mask, region, hint = component_mask(component, photo_id, size)
    return mask, region, hint
