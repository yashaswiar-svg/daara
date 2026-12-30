"""Re-texture the studio GLB without any diffusion, synthesis or colour transfer."""

import io
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image

from . import drapes, patterns

STAGE = Path(__file__).resolve().parents[1] / "frontend" / "public" / "stage"
DRAPE_DIR = Path(__file__).resolve().parents[1] / "models" / "drapes"
FABRIC_MATERIALS = ("Body", "Wrap", "Sleeve", "Pallu", "Fringe", "Blouse")

FIT_LIMITS = {
    "height": (146, 188, 165),
    "bust": (76, 116, 90),
    "waist": (60, 102, 74),
    "hips": (84, 128, 98),
    "shoulder": (32, 50, 40),
    "sleeve": (18, 34, 25),
}


def clean_fit(fit):
    out = {}
    for key, (low, high, default) in FIT_LIMITS.items():
        val = (fit or {}).get(key, default)
        try:
            num = int(val)
        except (TypeError, ValueError):
            num = default
        out[key] = max(low, min(high, num))
    return out


def fit_positions(p, fit):
    x, y, z = p[:, 0].copy(), p[:, 1].copy(), p[:, 2].copy()
    gauss = lambda c, s: np.exp(-(((y - c) / s) ** 2))
    smooth = lambda a, b, v: (
        lambda t: t * t * (3 - 2 * t)
    )(np.clip((v - a) / (b - a), 0, 1))
    chest, hip, waist = gauss(1.226, 0.114), gauss(0.836, 0.171), gauss(1.022, 0.102)
    shoulder = gauss(1.31, 0.088)
    b = (fit["bust"] - 90) / 90
    w = (fit["waist"] - 74) / 74
    h = (fit["hips"] - 98) / 98
    s = (fit["shoulder"] - 40) / 40
    sl = (fit["sleeve"] - 25) / 25
    delta = (
        (b * chest + w * waist + h * hip) * 0.88 * (1 - smooth(1.27, 1.395, y))
        + s * 0.42 * shoulder
    )
    hand = (
        smooth(0.175, 0.28, np.abs(x))
        * (1 - smooth(1.18, 1.38, y))
        * smooth(0.56, 0.72, y)
    )
    add = np.sign(x) * hand * (
        0.167 * h * hip + 0.129 * b * chest + 0.145 * w * waist + 0.025 * h
    )
    nx = x * (1 + delta * (1 - hand)) + add
    ny = (
        y
        + (np.clip(y / 1.43, 0, 1) - 0.5) * (fit["height"] - 165) * 0.01
        - sl * 0.055 * hand
    )
    nz = z * (1 + delta * 0.92 * (1 - hand))
    return np.stack([nx, ny, nz], axis=1).astype("<f4")


def _seamless_edge_blend(patch: Image.Image, wrap_x: bool, wrap_y: bool) -> Image.Image:
    """Feather only a narrow outer strip across wrap boundaries so motifs stay pixel-exact inside."""
    arr = np.asarray(patch, dtype=np.float32).copy()
    h, w = arr.shape[:2]
    if wrap_x and w >= 24:
        pad = max(2, min(6, w // 48))
        alpha = (0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, pad, dtype=np.float32)))[None, :, None]
        left = arr[:, :pad].copy()
        right = arr[:, -pad:].copy()
        avg = 0.5 * (left + right)
        arr[:, :pad] = avg * (1.0 - alpha) + left * alpha
        arr[:, -pad:] = right * (1.0 - alpha) + avg * alpha
    if wrap_y and h >= 24:
        pad = max(2, min(6, h // 48))
        alpha = (0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, pad, dtype=np.float32)))[:, None, None]
        top = arr[:pad, :].copy()
        bot = arr[-pad:, :].copy()
        avg = 0.5 * (top + bot)
        arr[:pad, :] = avg * (1.0 - alpha) + top * alpha
        arr[-pad:, :] = bot * (1.0 - alpha) + avg * alpha
    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGB")


def _encode_texture_with_zari(tex: Image.Image) -> bytes:
    """Pack real extracted gold/silver zari shimmer into alpha (255 = matte, 64 = metallic).

    RGB channels stay 100% untouched; glTF default alphaMode=OPAQUE keeps external viewers solid.
    """
    rgb = tex.convert("RGB")
    zari_mask = np.asarray(patterns.extract_zari_mask(rgb), dtype=np.float32)
    alpha = np.clip(255.0 - zari_mask * 0.75, 64.0, 255.0).astype(np.uint8)
    rgba = np.dstack([np.asarray(rgb, dtype=np.uint8), alpha])
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, "PNG", compress_level=2)
    return buf.getvalue()


def _natural_repeat_unit(im: Image.Image, target_w: int, fallback_unit: int) -> int:
    """Use autocorrelation repeat detection on tiled panels (when fallback_unit < target_w)."""
    if fallback_unit >= target_w:
        return fallback_unit
    try:
        px, _ = patterns.estimate_repeat_unit(im)
    except Exception:
        return fallback_unit
    if 24 <= px <= im.width * 0.75:
        ratio = px / max(1, im.width)
        return max(min(target_w, 96), min(target_w, round(fallback_unit * max(0.55, min(1.35, ratio * 2.0)))))
    return fallback_unit


def maps(doc, path):
    def take(name):
        part = doc["parts"].get(name)
        if part and part.get("box"):
            p = path / (name + ".png")
            if p.is_file():
                with Image.open(p) as im:
                    return im.convert("RGB")

    body = take("body")
    if not body:
        raise ValueError("Select a body area before trying on this saree.")
    border = take("border")
    pallu = take("pallu")
    blouse = take("blouse")
    if border and border.height > border.width:
        border = border.transpose(Image.Transpose.ROTATE_90)

    def repeat(im, w, h, unit):
        unit = min(w, unit)
        dy = max(16, min(1536, round(im.height * unit / im.width)))
        patch = im.resize((unit, dy), Image.Resampling.LANCZOS)
        patch = _seamless_edge_blend(patch, w > unit, h > dy)
        target = Image.new("RGB", (w, h))
        for y in range(0, h, dy):
            for x in range(0, w, unit):
                target.paste(patch, (x, y))
        return target

    def trim(w, h):
        period = max(36, min(w, round(h * border.width / border.height)))
        patch = border.resize((period, h), Image.Resampling.LANCZOS)
        patch = _seamless_edge_blend(patch, w > period, False)
        band = Image.new("RGB", (w, h))
        for x in range(0, w, period):
            band.paste(patch, (x, 0))
        return band

    def make(w, h, width, hem, side=0, end=False):
        natural_u = _natural_repeat_unit(body, w, width)
        tex = repeat(body, w, h, natural_u)
        if end and pallu:
            L = min(
                round(h * 0.85),
                max(round(0.46 * h), round(pallu.height * w / pallu.width)),
            )
            tex.paste(pallu.resize((w, L), Image.Resampling.LANCZOS), (0, h - L))
        if border:
            if side:
                t = trim(h, side).transpose(Image.Transpose.ROTATE_90)
                tex.paste(t, (0, 0))
                tex.paste(t, (w - side, 0))
            tex.paste(trim(w, hem), (0, h - hem))
        return _encode_texture_with_zari(tex)

    sizes = patterns.dynamic_texture_sizes()
    b_w, b_h, b_u, b_hem = sizes["Body"]
    w_w, w_h, w_u, w_hem = sizes["Wrap"]
    s_w, s_h, s_u, s_hem = sizes["Sleeve"]
    p_w, p_h, p_u, p_hem = sizes["Pallu"]
    out = {
        "Body": make(b_w, b_h, b_u, b_hem),
        "Wrap": make(w_w, w_h, w_u, w_hem, max(12, round(w_w * 43 / 640))),
        "Sleeve": make(s_w, s_h, s_u, s_hem),
        "Pallu": make(p_w, p_h, p_u, p_hem, max(12, round(p_w * 39 / 640)), True),
    }
    if blouse:
        natural_bu = _natural_repeat_unit(blouse, s_w, s_u)
        out["Blouse"] = _encode_texture_with_zari(repeat(blouse, s_w, s_h, natural_bu))
    return out


def front_drape(arrays):
    """A second, illustrative seedha palla. Route the shoulder panel across the front."""
    # Move shoulder wrap around the back and mirror to the right shoulder.
    for name in ("Wrap",):
        p, n, _ = arrays[name]
        p[:, [0, 2]] *= -1
        n[:, [0, 2]] *= -1
        t = np.clip((1.34 - p[:, 1]) / 0.4, 0, 1)
        p[:, 2] -= 0.016 * t
        p[:, 0] -= 0.018 * t
    p, n, uv = arrays["Pallu"]
    old = p.copy()
    U = np.unique(uv[:, 0])
    V = np.unique(uv[:, 1])
    u, v = uv.T

    def spline(points):
        return np.interp(v, np.linspace(0, 1, len(points)), points)

    # Transition from the shoulder to a gathered cloth crossing to the other hip.
    start = -old[:, 0]
    left = spline([-0.05, 0.01, 0.096, 0.165, 0.177, 0.151, 0.103, 0.068, 0.033])
    right = spline(
        [-0.19, -0.173, -0.172, -0.184, -0.208, -0.215, -0.218, -0.215, -0.206]
    )
    x = left + (right - left) * u
    blend = np.clip(v * 12, 0, 1)
    x = blend * x + (1 - blend) * start
    y = old[:, 1] + np.clip(v * 2, 0, 1) * (0.059 * (1 - u) ** 2 + 0.04 * v)
    z = (
        spline([0.044, 0.142, 0.175, 0.166, 0.188, 0.207, 0.224, 0.229, 0.239])
        - 0.051 * (x / 0.23) ** 2
    )
    z += 0.009 * np.sin(u * 29 - 2 * v) + 0.004 * np.cos(u * 56 + 3 * v)
    p[:, 0] = x
    p[:, 1] = y
    p[:, 2] = blend * z + (1 - blend) * -old[:, 2]
    grid = p.reshape(len(V), len(U), 3)
    normals = np.cross(np.gradient(grid, axis=0), np.gradient(grid, axis=1)).reshape(
        -1, 3
    )
    n[:] = normals / np.maximum(
        0.000001, np.linalg.norm(normals, axis=1, keepdims=True)
    )
    # Move tassels and the gold beads that belong to the hem.
    for name in ("Fringe", "Gold"):
        g, gn, _ = arrays[name]
        valid = np.where((g[:, 1] < 0.34) & (g[:, 1] > 0.14))[0]
        if len(valid):
            nearest = np.argmin(
                np.linalg.norm(g[valid, None, :] - old[None, v == 1, :], axis=-1),
                axis=1,
            )
            offset = g[valid] - old[v == 1][nearest]
            g[valid] = p[v == 1][nearest] + offset * [-1, 1, -1]
            gn[valid] *= [-1, 1, -1]
    # Route the thin gold piping along the back waist with the wrap.
    g, gn, _ = arrays["Gold"]
    # Use the original seam, avoiding nearby bangles.
    wrap, _, wrap_uv = arrays["Wrap"]
    w = wrap[wrap_uv[:, 1] == 1]
    src = w.copy()
    t = np.clip((1.34 - w[:, 1]) / 0.4, 0, 1)
    src[:, 0] = -(w[:, 0] + 0.018 * t)
    src[:, 2] = -(w[:, 2] + 0.016 * t)
    ids = np.where((g[:, 1] > 0.72) & (g[:, 1] < 1.025))[0]
    if len(ids):
        dist = np.linalg.norm(g[ids, None, :] - src[None, :, :], axis=2).min(axis=1)
        ids = ids[dist < 0.011]
        g[ids, 0] = -g[ids, 0] - 0.018
        g[ids, 2] = -g[ids, 2] - 0.016
        gn[ids] *= [-1, 1, -1]


def _normals(arrays, names):
    for name in names:
        p, n, uv = arrays[name]
        U = np.unique(uv[:, 0])
        V = np.unique(uv[:, 1])
        grid = p.reshape(len(V), len(U), 3)
        vec = np.cross(np.gradient(grid, axis=0), np.gradient(grid, axis=1)).reshape(
            -1, 3
        )
        n[:] = vec / np.maximum(1e-6, np.linalg.norm(vec, axis=1, keepdims=True))


def _carry_hem(arrays, old, new, v, flip=(1, 1, 1)):
    hem = v > 0.96
    ref = old[hem]
    dest = new[hem]
    sign = np.asarray(flip, dtype="float32")
    for name in ("Fringe", "Gold"):
        g, gn, _ = arrays[name]
        valid = np.where((g[:, 1] < 0.34) & (g[:, 1] > 0.14))[0]
        if not len(valid) or not len(ref):
            continue
        nearest = np.argmin(
            np.linalg.norm(g[valid, None, :] - ref[None, :, :], axis=-1), axis=1
        )
        offset = g[valid] - ref[nearest]
        g[valid] = dest[nearest] + offset * sign
        gn[valid] *= sign


def atpoure_drape(arrays):
    p, n, uv = arrays["Pallu"]
    old = p.copy()
    u, v = uv.T
    fold = np.sin(u * 22 - 1.4 * v) * 0.011 * v
    p[:, 0] = old[:, 0] * (1 - 0.48 * v) + 0.05 * v + fold * 0.5
    p[:, 1] = old[:, 1] + 0.042 * (1 - u) * v
    p[:, 2] = -old[:, 2] * 0.94 + 0.016 + fold + 0.014 * v * (1 - u)
    _normals(arrays, ("Pallu",))
    _carry_hem(arrays, old, p, v, (1, 1, -1))
    w, wn, wuv = arrays["Wrap"]
    shoulder = np.clip((w[:, 1] - 1.21) / 0.17, 0, 1) * np.clip(
        (w[:, 0] + 0.02) / 0.2, 0, 1
    )
    w[:, 2] += 0.007 * shoulder * np.sin(wuv[:, 0] * 34)
    _normals(arrays, ("Wrap",))


def nauvari_drape(arrays):
    body, bn, _ = arrays["Body"]
    theta = np.arctan2(body[:, 2], body[:, 0])
    pleat = np.clip((0.98 - body[:, 1]) / 0.72, 0, 1)
    wave = 0.013 * np.sin(theta * 18 + body[:, 1] * 5) * pleat
    radius = np.maximum(0.001, np.hypot(body[:, 0], body[:, 2]))
    body[:, 0] += wave * body[:, 0] / radius
    body[:, 2] += wave * body[:, 2] / radius
    wrap, wn, _ = arrays["Wrap"]
    wt = np.arctan2(wrap[:, 2], wrap[:, 0])
    ww = 0.008 * np.sin(wt * 14 + wrap[:, 1] * 6) * np.clip(
        (1.15 - wrap[:, 1]) / 0.35, 0, 1
    )
    wr = np.maximum(0.001, np.hypot(wrap[:, 0], wrap[:, 2]))
    wrap[:, 0] += ww * wrap[:, 0] / wr
    wrap[:, 2] += ww * wrap[:, 2] / wr
    p, n, uv = arrays["Pallu"]
    old = p.copy()
    u, v = uv.T
    x = -0.03 - 0.13 * (1 - v) + 0.29 * v + 0.055 * np.sin(v * np.pi) * (u - 0.5)
    y = old[:, 1] + 0.08 * v * (1 - u)
    z = 0.13 + 0.055 * np.sin(u * np.pi) + 0.009 * np.sin(u * 26 - 3 * v)
    blend = np.clip(v * 9, 0, 1)
    p[:, 0] = blend * x + (1 - blend) * -old[:, 0]
    p[:, 1] = y
    p[:, 2] = blend * z + (1 - blend) * -old[:, 2]
    _normals(arrays, ("Body", "Wrap", "Pallu"))
    _carry_hem(arrays, old, p, v, (1, 1, -1))


DRAPES = {
    "nivi": None,
    "seedha": front_drape,
    "atpoure": atpoure_drape,
    "nauvari": nauvari_drape,
}


def valid_drape_glb(raw, fabric_names=FABRIC_MATERIALS):
    """Check a baked GLB keeps Dhaaga's material, UV and accessor layout."""
    try:
        if raw[:4] != b"glTF" or int.from_bytes(raw[4:8], "little") != 2:
            return False
        end = 20 + int.from_bytes(raw[12:16], "little")
        spec = json.loads(raw[20:end])
        binary = raw[end + 8 :]
        if len(binary) < spec["buffers"][0]["byteLength"]:
            return False
        names = {m.get("name") for m in spec["materials"]}
        if not set(fabric_names).issubset(names):
            return False
        for mesh in spec["meshes"]:
            prim = mesh["primitives"][0]
            for key in ("POSITION", "NORMAL", "TEXCOORD_0"):
                acc = spec["accessors"][prim["attributes"][key]]
                view = spec["bufferViews"][acc["bufferView"]]
                stride = 3 if key != "TEXCOORD_0" else 2
                size = acc["count"] * stride * 4
                offset = acc.get("byteOffset", 0) + view.get("byteOffset", 0)
                if acc["componentType"] != 5126 or offset + size > len(binary):
                    return False
        return True
    except (KeyError, IndexError, TypeError, ValueError):
        return False


def baked_drape(style, directory=None):
    base_dir = Path(DRAPE_DIR if directory is None else directory)
    candidate = base_dir / (style + ".glb")
    if candidate.is_file() and valid_drape_glb(candidate.read_bytes()):
        return candidate
    if directory is None:
        base_style = drapes.CULTURAL_DRAPES.get(style, {}).get("base_geometry")
        if base_style and base_style != style:
            fallback = base_dir / (base_style + ".glb")
            if fallback.is_file() and valid_drape_glb(fallback.read_bytes()):
                return fallback
    return None


def model(doc=None, path=None, style="nivi", fit=None):
    """Swap material images in a compatible GLB container, leaving face UVs intact."""
    baked = baked_drape(style)
    raw = (baked or (STAGE / "Dhaaga.glb")).read_bytes()
    end = 20 + int.from_bytes(raw[12:16], "little")
    spec = json.loads(raw[20:end])
    binary = bytearray(raw[end + 8 :])

    def get(i):
        acc = spec["accessors"][i]
        view = spec["bufferViews"][acc["bufferView"]]
        return np.frombuffer(
            binary,
            dtype="<f4",
            count=view["byteLength"] // 4,
            offset=view.get("byteOffset", 0),
        ).reshape(acc["count"], -1)

    base_style = drapes.CULTURAL_DRAPES.get(style, {}).get("base_geometry", style)
    if (not baked and DRAPES.get(base_style)) or (style != base_style and style in drapes.CULTURAL_DRAPES):
        mesh = {m["name"]: m["primitives"][0]["attributes"] for m in spec["meshes"]}
        arrays = {
            name: tuple(get(a[k]) for k in ("POSITION", "NORMAL", "TEXCOORD_0"))
            for name, a in mesh.items()
        }
        if not baked and DRAPES.get(base_style):
            DRAPES[base_style](arrays)
        drapes.apply_regional_variation(arrays, style)
        del arrays
        for a in mesh.values():
            for k in ("POSITION", "NORMAL"):
                data = get(a[k])
                spec["accessors"][a[k]].update(
                    min=data.min(axis=0).tolist(), max=data.max(axis=0).tolist()
                )
                del data
    if fit:
        params = clean_fit(fit)
        mesh = {m["name"]: m["primitives"][0]["attributes"] for m in spec["meshes"]}
        for attrs in mesh.values():
            data = get(attrs["POSITION"])
            data[:] = fit_positions(data, params)
            del data

        def _normals_from_indices(name, attrs):
            pos = get(attrs["POSITION"]).copy()
            prim = next(m["primitives"][0] for m in spec["meshes"] if m["name"] == name)
            idx_acc = spec["accessors"][prim["indices"]]
            idx_view = spec["bufferViews"][idx_acc["bufferView"]]
            comp = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32}[idx_acc["componentType"]]
            start = idx_view.get("byteOffset", 0)
            idx = np.frombuffer(
                bytes(binary[start : start + idx_view["byteLength"]]),
                dtype=comp,
                count=idx_acc["count"],
            ).reshape(-1, 3)
            out = np.zeros_like(pos)
            tri = pos[idx]
            tn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            for axis in range(3):
                np.add.at(out[:, axis], idx[:, 0], tn[:, axis])
                np.add.at(out[:, axis], idx[:, 1], tn[:, axis])
                np.add.at(out[:, axis], idx[:, 2], tn[:, axis])
            out /= np.maximum(1e-6, np.linalg.norm(out, axis=1, keepdims=True))
            nrm = get(attrs["NORMAL"])
            nrm[:] = out.astype("<f4")
            del pos, nrm, out, tri, tn, idx

        for name, attrs in mesh.items():
            try:
                _normals_from_indices(name, attrs)
            except Exception:
                pass

        for attrs in mesh.values():
            for k in ("POSITION", "NORMAL"):
                data = get(attrs[k])
                spec["accessors"][attrs[k]].update(
                    min=data.min(axis=0).tolist(), max=data.max(axis=0).tolist()
                )
                del data
    if doc:
        fabrics = maps(doc, path)
        for m in spec["materials"]:
            mat = m["pbrMetallicRoughness"]
            if m["name"] in fabrics:
                img = fabrics[m["name"]]
                if "baseColorTexture" in mat:
                    idx = mat["baseColorTexture"]["index"]
                    view = spec["bufferViews"][
                        spec["images"][spec["textures"][idx]["source"]]["bufferView"]
                    ]
                    # Remove the now unused demo motif bytes from the file.
                    start = view["byteOffset"]
                    binary[start : start + view["byteLength"]] = bytes(view["byteLength"])
                    binary.extend(b"\0" * (-len(binary) % 4))
                    view.update(byteOffset=len(binary), byteLength=len(img))
                    binary.extend(img)
                else:
                    # Attach a new PNG texture (e.g. uploaded Blouse crop) without flattening it.
                    binary.extend(b"\0" * (-len(binary) % 4))
                    bv_idx = len(spec["bufferViews"])
                    spec["bufferViews"].append(
                        {"buffer": 0, "byteOffset": len(binary), "byteLength": len(img)}
                    )
                    binary.extend(img)
                    img_idx = len(spec["images"])
                    spec["images"].append({"bufferView": bv_idx, "mimeType": "image/png"})
                    tex_idx = len(spec["textures"])
                    spec["textures"].append({"source": img_idx})
                    mat["baseColorTexture"] = {"index": tex_idx}
                    mat["baseColorFactor"] = [1.0, 1.0, 1.0, 1.0]
            if m["name"] in {"Fringe", "Blouse"} and m["name"] not in fabrics:
                mat["baseColorFactor"] = [
                    (v / 255) ** 2.2 for v in bytes.fromhex(doc["colour"][1:])
                ] + [1.0]
    binary.extend(b"\0" * (-len(binary) % 4))
    spec["buffers"][0]["byteLength"] = len(binary)
    head = json.dumps(spec, separators=(",", ":")).encode()
    head += b" " * (-len(head) % 4)
    return (
        struct.pack(
            "<4sIIII", b"glTF", 2, len(head) + len(binary) + 28, len(head), 0x4E4F534A
        )
        + head
        + struct.pack("<I4s", len(binary), b"BIN\0")
        + binary
    )
