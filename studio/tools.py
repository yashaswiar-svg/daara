"""Real MCP server for desktop assistants, plus the studio's small command router."""

import base64
import io
import re
from typing import Literal

from mcp.server.fastmcp import FastMCP, Image
from PIL import Image as Photo

from . import classify, collections, products, saree_library, store, vision

mcp = FastMCP("Dhaaga")
Part = Literal["full", "body", "border", "pallu", "texture", "work"]
Style = Literal["nivi", "seedha", "atpoure", "nauvari"]


@mcp.tool()
def list_sarees() -> list[dict]:
    """List saved local photo IDs and names to select one for further analysis."""
    return [
        {"id": d["id"], "name": d["name"], "created": d["created"]}
        for d in store.history()
    ]


@mcp.tool()
def analyse_saree(
    photo_base64: str = "",
    sample: Literal["flat", "worn"] = "flat",
    layout: Literal["auto", "flat", "worn"] = "auto",
) -> dict:
    """Create a local analysis from base64 JPG/PNG/WebP bytes or a bundled demo when omitted."""
    if len(photo_base64) > vision.LIMIT * 4 // 3 + 8:
        raise ValueError("Choose a smaller file.")
    if photo_base64:
        raw = base64.b64decode(photo_base64, validate=True)
        return store.create(raw, "MCP upload", layout)
    name = store.SAMPLES[sample]
    return store.create((store.ROOT / "samples" / name).read_bytes(), name, layout)


@mcp.tool()
def import_product_link(
    url: str, photo_number: int = 1, layout: Literal["auto", "flat", "worn"] = "auto"
) -> dict:
    """Fetch a public HTTPS shop page or photo and analyse a selected image locally. Photo numbers start at 1. Only use a link supplied for import. No sign-in or purchase."""
    if not 1 <= photo_number <= 5:
        raise ValueError("Choose a photo number between 1 and 5.")
    listing = products.inspect(url)
    if not listing.photos:
        raise ValueError(listing.note)
    return products.analyse(listing, photo_number - 1, layout)


@mcp.tool()
def get_regions(photo_id: str) -> dict:
    """Read the actual source coordinates, labels and review states. Guesses are not verified."""
    return store.read(photo_id)


@mcp.tool()
def get_detail(photo_id: str, part: Part, clarity: bool = False) -> Image:
    """Return a reduced preview of a real crop as PNG, optionally with luminance sharpening."""
    p = store.image_file(photo_id, part, clarity)
    buf = io.BytesIO()
    with Photo.open(p) as im:
        vision.scaled(im, 1100).save(buf, "PNG")
    return Image(data=buf.getvalue(), format="png")


@mcp.tool()
def prepare_try_on(
    photo_id: str,
    drape: Style = "nivi",
    height: int | None = None,
    bust: int | None = None,
    waist: int | None = None,
    hips: int | None = None,
    shoulder: int | None = None,
    sleeve: int | None = None,
) -> dict:
    """Prepare a downloadable 3D preview using the current image samples, optionally fitted to cm measurements. Illustrative, not an exact fit."""
    fit = {
        k: v
        for k, v in (
            ("height", height),
            ("bust", bust),
            ("waist", waist),
            ("hips", hips),
            ("shoulder", shoulder),
            ("sleeve", sleeve),
        )
        if v is not None
    }
    f = store.glb(photo_id, drape, fit or None)
    query = "&" + "&".join(f"{k}={v}" for k, v in fit.items()) if fit else ""
    return {
        "model": str(f),
        "url": f"/api/photos/{photo_id}/model/{drape}" + query,
        "fit": "illustrative",
    }


@mcp.tool()
def guide_view(
    photo_id: str,
    part: Part = "full",
    clarity: bool = False,
    stage: bool = False,
    drape: Style = "nivi",
) -> dict:
    """Resolve a studio control to an existing crop or a named mannequin view."""
    d = store.read(photo_id)
    if not d["parts"][part]["box"]:
        raise ValueError(
            "That section is marked as hidden. Select a visible area first."
        )
    if stage:
        if not d["parts"]["body"]["box"]:
            raise ValueError("Choose a body area to preview the drape.")
        return {"action": "stage", "part": part, "drape": drape}
    if clarity and part != "full":
        store.image_file(photo_id, part, True)
    return {"action": "detail", "part": part, "clarity": clarity and part != "full"}


_ASSISTANT_CTX: dict[str, list[dict]] = {}


def _adjust_hex(hex_code: str, factor: float) -> str:
    h = hex_code.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    if factor < 1.0:
        r, g, b = int(r * factor), int(g * factor), int(b * factor)
    else:
        r = min(255, int(r + (255 - r) * (factor - 1.0)))
        g = min(255, int(g + (255 - g) * (factor - 1.0)))
        b = min(255, int(b + (255 - b) * (factor - 1.0)))
    return f"#{r:02X}{g:02X}{b:02X}"


def _push_ctx(uid: str, entry: dict) -> None:
    hist = _ASSISTANT_CTX.setdefault(uid, [])
    hist.append(entry)
    if len(hist) > 10:
        del hist[:-10]


async def interpret(uid, text):
    """Intentionally bounded deterministic command parser with multi-turn context. No general code, uploads or deletes."""
    lower = (text or "").strip().lower()
    words = set(re.findall("[a-z]+", lower))
    ctx_list = _ASSISTANT_CTX.get(uid, [])
    last_ctx = ctx_list[-1] if ctx_list else None

    if any(k in lower for k in ("restore original", "restore the original", "reset design")):
        _ASSISTANT_CTX.pop(uid, None)
        return {
            "action": "restore_original",
            "engine": "deterministic_command_parser",
            "message": "Restored the original unmodified saree design.",
        }

    if any(k in lower for k in ("previous version", "undo", "revert", "go back")):
        if len(ctx_list) >= 2:
            ctx_list.pop()
            prev = ctx_list[-1]
            return {
                "action": "undo_version",
                "restored": prev,
                "engine": "deterministic_command_parser",
                "message": f"Restored previous version ({prev.get('part', 'body')} {prev.get('hex', '')}).",
            }
        return {
            "action": "undo_version",
            "restored": None,
            "engine": "deterministic_command_parser",
            "message": "Already at the original version.",
        }

    if any(k in lower for k in ("darker", "lighter", "brighter")) and last_ctx and last_ctx.get("hex"):
        factor = 0.7 if "darker" in lower else 1.25
        adj_hex = _adjust_hex(last_ctx["hex"], factor)
        entry = {
            "action": "recolour",
            "part": last_ctx.get("part", "body"),
            "target_color": ("darker " if factor < 1.0 else "lighter ") + str(last_ctx.get("target_color", "")),
            "hex": adj_hex,
            "preserve": list(last_ctx.get("preserve", ["zari", "embroidery"])),
            "engine": "deterministic_command_parser",
        }
        _push_ctx(uid, entry)
        return entry

    if any(k in lower for k in ("try this saree on my photo", "try this design on my photo", "try it on my", "uploaded photo", "my photo", "on my photo", "on myself")):
        return {
            "action": "vton_personal",
            "mode": "personal_vton",
            "requires_confirmation": True,
            "engine": "deterministic_command_parser",
            "message": "Opened Mode D (Personal Try-On). Upload a full-body photo and confirm consent.",
        }

    if any(k in lower for k in ("human model", "fashion model", "on a model")):
        return {
            "action": "vton_model",
            "mode": "ai_model",
            "requires_confirmation": True,
            "engine": "deterministic_command_parser",
            "message": "Opened Mode C (Fashion Model Try-On). Confirm consent to generate preview.",
        }

    if "compare" in words or "तुलना" in lower or "పోల్చు" in lower:
        hist = [d["id"] for d in store.history()[:4]]
        if uid not in hist:
            hist = [uid] + hist[:3]
        return {
            "action": "compare",
            "comparison": collections.compare_sarees(hist),
            "engine": "deterministic_command_parser",
            "message": "Opened side-by-side comparison.",
        }

    if any(w in words for w in ("keep", "preserve")) and last_ctx and last_ctx.get("hex") and "change" not in words:
        extra_preserve = [k for k in ("zari", "border", "pallu", "embroidery", "motifs") if k in words]
        merged = list(dict.fromkeys(list(last_ctx.get("preserve", [])) + extra_preserve))
        entry = {**last_ctx, "preserve": merged, "engine": "deterministic_command_parser"}
        _push_ctx(uid, entry)
        return entry

    if any(w in words for w in ("change", "recolour", "recolor", "keep", "preserve", "make")) and (
        any(c in lower for c in _COLOUR_WORDS) or re.search(r"#[0-9a-f]{6}\b", lower)
    ):
        plan = parse_recolour_command(text)
        entry = {"action": "recolour", **plan, "engine": "deterministic_command_parser"}
        _push_ctx(uid, entry)
        return entry

    if ("బార్డర్" in lower or "बॉर्डर" in lower) and ("ఆకుపచ్చ" in lower or "हरा" in lower):
        entry = {
            "action": "recolour",
            "part": "border",
            "target_color": "green",
            "hex": "#1B6B3A",
            "preserve": ["zari", "embroidery"],
            "engine": "deterministic_command_parser",
        }
        _push_ctx(uid, entry)
        return entry

    names = {
        "border": {"border", "hem", "edge"},
        "work": {"zari", "embroidery", "work"},
        "pallu": {"pallu", "palla"},
        "texture": {"weave", "texture", "fabric"},
        "body": {"body", "pattern", "motif", "buti"},
        "full": {"whole", "full", "original", "photo"},
    }
    part = next((k for k, v in names.items() if v & words), None)
    lower = text.lower()
    stage = bool(
        words
        & {
            "mannequin",
            "doll",
            "try",
            "tryon",
            "drape",
            "nivi",
            "gujarati",
            "seedha",
            "bengali",
            "atpoure",
            "maharashtrian",
            "nauvari",
            "spin",
            "model",
            "rotate",
            "stage",
            "viewer",
            "virtual",
            "wear",
            "wearing",
        }
        or any(
            key in lower
            for key in ("3d", "3-d", "three d", "three-dimensional", "try on", "try-on")
        )
    )
    if not part and not stage:
        stage = bool(
            words & {"show", "see", "display", "view", "preview", "put"}
            and words & {"saree", "sari", "outfit", "dress", "it", "this", "on"}
        )
    if not part and not stage:
        raise ValueError(
            "Try “Show in 3D”, “Sharpen the border”, “Show pallu” or “Try Gujarati drape”."
        )
    opts = {
        "photo_id": uid,
        "part": part or "full",
        "stage": stage,
        "clarity": bool(
            words & {"sharpen", "enhance", "clarity", "clear", "clearer", "sharper"}
        ),
        "drape": next(
            (
                s
                for s, keys in (
                    ("seedha", {"gujarati", "seedha"}),
                    ("atpoure", {"bengali", "atpoure"}),
                    ("nauvari", {"maharashtrian", "nauvari"}),
                )
                if words & keys
            ),
            "nivi",
        ),
    }
    try:
        result = await mcp.call_tool("guide_view", opts)
        if isinstance(result, tuple):
            result = result[1]
        if isinstance(result, dict):
            return result
        import json

        return json.loads(result[0].text)
    except Exception as e:
        raise ValueError(
            "This view is unavailable. Review the selected area and body crop first."
        ) from e


_COLOUR_WORDS: dict[str, str] = {
    "crimson": "#8B0000",
    "red": "#B22222",
    "maroon": "#800000",
    "emerald": "#046307",
    "emerald green": "#046307",
    "dark green": "#0F4D26",
    "green": "#1B6B3A",
    "royal blue": "#1E3A8A",
    "blue": "#1D4ED8",
    "navy": "#0F172A",
    "gold": "#C5A028",
    "yellow": "#EAB308",
    "pink": "#DB2777",
    "magenta": "#A21CAF",
    "purple": "#6B21A8",
    "ivory": "#F5F0E6",
    "black": "#1A1A1A",
    "orange": "#EA580C",
    "teal": "#0F766E",
}


def parse_recolour_command(text: str) -> dict:
    """Parse a bounded natural-language recolouring instruction into structured region edits."""
    low = (text or "").strip().lower()
    if not low:
        raise ValueError("Provide a recolouring instruction, e.g. 'change body to emerald green'.")
    edit_clause = re.split(r"\b(?:keep|preserve|without changing)\b", low, maxsplit=1)[0]
    part = "body"
    best_idx = len(edit_clause) + 1
    for p in ("border", "pallu", "blouse", "embroidery", "sleeves", "body"):
        idx = edit_clause.find(p)
        if idx != -1 and idx < best_idx:
            best_idx = idx
            part = p
    chosen_name = None
    chosen_hex = None
    for cname in sorted(_COLOUR_WORDS, key=len, reverse=True):
        if cname in low:
            chosen_name = cname
            chosen_hex = _COLOUR_WORDS[cname]
            break
    if not chosen_hex:
        m = re.search(r"#[0-9a-f]{6}\b", low)
        if m:
            chosen_hex = m.group(0).upper()
            chosen_name = chosen_hex
    if not chosen_hex:
        raise ValueError("Could not identify target colour name or hex code.")
    preserve = [k for k in ("zari", "border", "pallu", "embroidery", "motifs") if k != part and (k in low or "keep" in low or "preserve" in low)]
    if not preserve:
        preserve = [k for k in ("zari", "embroidery") if k != part]
    return {"part": part, "target_color": chosen_name, "hex": chosen_hex, "preserve": preserve}


@mcp.tool()
def saree_library_lookup(query: str = "", region: str = "") -> dict:
    """Search the 30-variety researched Indian Saree Knowledge Library."""
    return saree_library.list_varieties(q=query, region=region)


@mcp.tool()
def compare_sarees_mcp(photo_ids: list[str]) -> dict:
    """Compare up to 4 saved saree analyses side-by-side."""
    return collections.compare_sarees(photo_ids)


@mcp.tool()
def classify_saree_input(photo_id: str) -> dict:
    """Classify a saved saree photograph input type (flat_lay, worn, closeup, etc.)."""
    d = store.read(photo_id)
    with Photo.open(store.image_file(photo_id, "full")) as im:
        return classify.classify_input(im, layout_hint=d.get("layout", "auto"))


if __name__ == "__main__":
    mcp.run(transport="stdio")
