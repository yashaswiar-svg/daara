"""Single-user filesystem storage shared by FastAPI and the MCP server."""

from contextlib import contextmanager
from contextvars import ContextVar
import io
import json
import os
import re
import shutil
import threading
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

from . import drapes, vision as cv
from .integrations import vision_boxes
from .tailor import FIT_LIMITS, clean_fit, model

ROOT = Path(__file__).resolve().parents[1]
DATA = Path(os.getenv("DHAAGA_DATA", ROOT / "data")).expanduser().resolve()
lock = threading.RLock()
SAMPLES = {"flat": "Crimson-weave.jpg", "worn": "Mannequin.png"}
OWNER = ContextVar("dhaaga_owner", default=None)
OWNER_PATTERN = re.compile(r"^[a-f0-9]{16}$")


def public_mode():
    return os.getenv("DHAAGA_PUBLIC") == "1"


def owner_root(owner=None):
    if not public_mode():
        return DATA
    owner = owner or OWNER.get() or os.getenv("DHAAGA_OWNER")
    if not owner or not OWNER_PATTERN.fullmatch(owner):
        return DATA
    return DATA / "users" / owner


@contextmanager
def scoped(owner):
    token = OWNER.set(owner)
    try:
        yield
    finally:
        OWNER.reset(token)


def directory(uid):
    if not re.fullmatch(r"[a-f0-9]{32}", uid):
        raise FileNotFoundError
    return owner_root() / uid


def read(uid):
    return json.loads((directory(uid) / "manifest.json").read_text(encoding="utf8"))


def save(path, doc):
    tmp = path / "meta.tmp"
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf8")
    tmp.replace(path / "manifest.json")


def save_crop(p, im, part, box):
    target = p / (part + ".png")
    if box:
        cut = cv.crop(im, box)
        cut.save(p / "new.tmp", "PNG", compress_level=2)
        (p / "new.tmp").replace(target)
        return cut
    target.unlink(missing_ok=True)


def create(raw, filename, layout="auto", cloud=False, *, product=None):
    if layout not in ("auto", "flat", "worn"):
        raise ValueError("Select auto, flat or worn.")
    im, ext = cv.decode(raw)
    layout, regions, colour, analysis = cv.locate_full(im, layout)
    if cloud:
        regions = vision_boxes(im)
        analysis["method"] = "Cloud vision (OpenAI coordinates)"
    uid = uuid.uuid4().hex
    doc = {
        "id": uid,
        "name": Path(filename.replace("\\", "/")).name[:96] or "Upload",
        "width": im.width,
        "height": im.height,
        "created": datetime.now(timezone.utc).isoformat(),
        "layout": layout,
        "engine": "Cloud vision" if cloud else "Local vision",
        "colour": colour,
        "ext": ext,
        "revision": 1,
        "analysis": analysis,
        "parts": {},
    }
    if product:
        doc["product"] = product
        doc["name"] = product.get("title", doc["name"])[:140]
    regions["full"] = dict(box=[0, 0, *im.size], state="source")
    from . import accounts

    accounts.check_quota(OWNER.get() or os.getenv("DHAAGA_OWNER"))
    root = owner_root()
    root.mkdir(parents=True, exist_ok=True)
    p = root / ("." + uid)
    p.mkdir(mode=0o700)
    try:
        (p / ("original." + ext)).write_bytes(raw)
        cv.scaled(im, 1000).save(p / "preview.jpg", quality=91)
        cv.foreground(im, layout=layout).save(p / "foreground.png", "PNG", compress_level=3)
        for k in cv.PARTS:
            part_info = regions.get(k) or {"box": None, "state": "missing"}
            doc["parts"][k] = {**part_info, "label": cv.LABELS[k], "tip": cv.TIPS[k]}
            save_crop(p, im, k, part_info.get("box"))
        save(p, doc)
        p.rename(directory(uid))
    except BaseException:
        shutil.rmtree(p, ignore_errors=True)
        raise
    return doc


def history():
    root = owner_root()
    if not root.exists():
        return []
    docs = [
        read(p.parent.name)
        for p in root.glob("[0-9a-f]*/manifest.json")
        if re.fullmatch("[0-9a-f]{32}", p.parent.name)
    ]
    return sorted(docs, key=lambda d: d["created"], reverse=True)


def change(uid, k, box, revision):
    with lock:
        doc = read(uid)
        if doc["revision"] != revision:
            raise ValueError("This photo has changed. Reopen it and try again.")
        if k not in cv.PARTS[1:]:
            raise ValueError("Only detail crops can be adjusted.")
        if box is not None and (
            len(box) != 4
            or min(box[2:]) < 8
            or cv.asbox(box, doc["width"], doc["height"]) != box
        ):
            raise ValueError(
                "Choose a rectangle inside the source at least 8 pixels wide and tall."
            )
        p = directory(uid)
        with Image.open(p / "full.png") as im:
            patch = save_crop(p, im, k, box)
            if k == "body" and patch:
                doc["colour"] = "#%02x%02x%02x" % patch.resize((1, 1)).getpixel((0, 0))
        doc["revision"] += 1
        doc["parts"][k].update(box=box, state="confirmed" if box else "hidden")
        for f in p.glob("*.glb"):
            f.unlink(missing_ok=True)
        (p / (k + "-clarity.png")).unlink(missing_ok=True)
        save(p, doc)
        return doc


def redetect(uid, layout=None, revision=None, reset=False):
    if layout not in (None, "auto", "flat", "worn"):
        raise ValueError("Select auto, flat or worn.")
    with lock:
        doc = read(uid)
        if revision is not None and doc["revision"] != revision:
            raise ValueError("This photo has changed. Reopen it and try again.")
        p = directory(uid)
        with Image.open(p / "full.png") as im:
            det_layout, regions, colour, analysis = cv.locate_full(
                im, layout or doc["layout"]
            )
            body_changed = False
            for k in cv.PARTS[1:]:
                if reset or doc["parts"][k]["state"] != "confirmed":
                    doc["parts"][k]["box"] = regions[k]["box"]
                    doc["parts"][k]["state"] = regions[k]["state"]
                    save_crop(p, im, k, regions[k]["box"])
                    (p / (k + "-clarity.png")).unlink(missing_ok=True)
                    body_changed = body_changed or k == "body"
            doc["layout"] = det_layout
            doc["analysis"] = analysis
            if body_changed:
                doc["colour"] = colour
            doc["revision"] += 1
            for f in p.glob("*.glb"):
                f.unlink(missing_ok=True)
            save(p, doc)
            return doc


def image_file(uid, k, enhance=False):
    with lock:
        doc = read(uid)
        p = directory(uid)
        if k == "preview":
            return p / "preview.jpg"
        if k not in cv.PARTS or not doc["parts"][k]["box"]:
            raise FileNotFoundError
        f = p / (k + ".png")
        if not enhance:
            return f
        if k == "full":
            raise ValueError("Clarity is available for individual details.")
        dst = p / (k + "-clarity.png")
        if not dst.exists():
            with Image.open(f) as im:
                cv.clarity(im).save(dst, "PNG", compress_level=3)
        return dst


def glb(uid, style, fit=None):
    if style not in drapes.CULTURAL_DRAPES:
        raise ValueError("Choose a supported regional saree drape style.")
    params = clean_fit(fit) if fit else None
    tag = ""
    if params:
        default = {k: v[2] for k, v in FIT_LIMITS.items()}
        if params != default:
            tag = "-" + "-".join(str(params[k]) for k in FIT_LIMITS)
    with lock:
        if uid == "sample" and style == "nivi" and not tag:
            return ROOT / "frontend/public/stage/Dhaaga.glb"
        if uid == "sample":
            root = owner_root()
            root.mkdir(parents=True, exist_ok=True)
            d = None
            p = root
        else:
            d = read(uid)
            p = directory(uid)
        out = p / (style + tag + ".glb")
        if not out.exists():
            temp = out.with_suffix(".partial")
            temp.write_bytes(model(d, p, style, params))
            temp.replace(out)
        return out


def archive(uid):
    with lock:
        d = read(uid)
        buf = io.BytesIO()
        p = directory(uid)
        with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_STORED) as z:
            z.write(p / "manifest.json", "manifest.json")
            for key, info in d["parts"].items():
                if info["box"]:
                    z.write(p / (key + ".png"), key + ".png")
        return buf.getvalue()
