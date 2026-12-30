"""Phase 10.24.2: Universal isolated draped saree reference renderer (mannequin-free)."""

import io
import json
import struct
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image

from . import tailor

SAREE_ONLY_MESHES = ("Body", "Wrap", "Pallu", "Blouse", "Sleeve", "Fringe")


def render_isolated_drape_reference(
    doc: dict, path: Path, style: str = "nivi", out_size: tuple[int, int] = (576, 768)
) -> Image.Image:
    """Render only the textured saree garment meshes (no mannequin skin/head/jewellery) to PNG."""
    raw = tailor.model(doc, path, style=style)
    end = 20 + int.from_bytes(raw[12:16], "little")
    spec = json.loads(raw[20:end])
    binary = raw[end + 8 :]

    w, h = out_size
    canvas = np.full((h, w, 3), (245, 243, 240), dtype=np.uint8)
    zbuf = np.full((h, w), -1e9, dtype=np.float32)

    # Decode material textures from GLB
    mat_tex: dict[int, np.ndarray] = {}
    mat_col: dict[int, np.ndarray] = {}
    for mi, mat in enumerate(spec.get("materials", [])):
        pbr = mat.get("pbrMetallicRoughness", {})
        if "baseColorTexture" in pbr:
            tidx = pbr["baseColorTexture"]["index"]
            img_idx = spec["textures"][tidx]["source"]
            bv = spec["bufferViews"][spec["images"][img_idx]["bufferView"]]
            off = bv.get("byteOffset", 0)
            im_bytes = binary[off : off + bv["byteLength"]]
            with Image.open(io.BytesIO(im_bytes)) as tim:
                mat_tex[mi] = np.asarray(tim.convert("RGB"), dtype=np.uint8)
        elif "baseColorFactor" in pbr:
            f = pbr["baseColorFactor"][:3]
            mat_col[mi] = np.array([int(round((max(0.0, c) ** (1.0 / 2.2)) * 255)) for c in f], dtype=np.uint8)

    def _acc_array(acc_idx: int) -> np.ndarray:
        acc = spec["accessors"][acc_idx]
        bv = spec["bufferViews"][acc["bufferView"]]
        off = bv.get("byteOffset", 0) + acc.get("byteOffset", 0)
        comp = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}[acc["componentType"]]
        cols = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[acc["type"]]
        arr = np.frombuffer(binary, dtype=comp, count=acc["count"] * cols, offset=off)
        return arr.reshape(acc["count"], cols) if cols > 1 else arr

    # Orthographic framing matching mannequin saree bounds (x in [-0.42, 0.42], y in [0.0, 1.45])
    scale = min(w / 0.88, h / 1.52)
    cx, cy = w * 0.5, h * 0.94

    for mesh in spec.get("meshes", []):
        if mesh.get("name") not in SAREE_ONLY_MESHES:
            continue
        prim = mesh["primitives"][0]
        attrs = prim["attributes"]
        pos = _acc_array(attrs["POSITION"])
        nrm = _acc_array(attrs["NORMAL"])
        uv = _acc_array(attrs["TEXCOORD_0"])
        idx = _acc_array(prim["indices"]).reshape(-1, 3)
        mi = prim.get("material", 0)
        tex = mat_tex.get(mi)
        solid = mat_col.get(mi, np.array([160, 40, 50], dtype=np.uint8))

        # Project to screen
        sx = cx + pos[:, 0] * scale
        sy = cy - pos[:, 1] * scale
        sz = pos[:, 2]
        shade = np.clip(0.72 + 0.28 * np.maximum(0.0, nrm[:, 2]), 0.55, 1.0)

        # Fast triangle rasterization via bounding boxes on strided triangles for speed
        step = max(1, len(idx) // 18000)
        for i0, i1, i2 in idx[::step]:
            x0, x1, x2 = sx[i0], sx[i1], sx[i2]
            y0, y1, y2 = sy[i0], sy[i1], sy[i2]
            xlo = max(0, int(np.floor(min(x0, x1, x2))))
            xhi = min(w - 1, int(np.ceil(max(x0, x1, x2))))
            ylo = max(0, int(np.floor(min(y0, y1, y2))))
            yhi = min(h - 1, int(np.ceil(max(y0, y1, y2))))
            if xlo > xhi or ylo > yhi:
                continue
            det = (x1 - x0) * (y2 - y0) - (y1 - y0) * (x2 - x0)
            if abs(det) < 1e-4:
                continue
            xs = np.arange(xlo, xhi + 1, dtype=np.float32)[None, :]
            ys = np.arange(ylo, yhi + 1, dtype=np.float32)[:, None]
            u = ((y2 - y0) * (xs - x0) + (x0 - x2) * (ys - y0)) / det
            v = ((y0 - y1) * (xs - x0) + (x1 - x0) * (ys - y0)) / det
            g = 1.0 - u - v
            inside = (u >= -0.01) & (v >= -0.01) & (g >= -0.01)
            if not inside.any():
                continue
            zz = g * sz[i0] + u * sz[i1] + v * sz[i2]
            sub_z = zbuf[ylo : yhi + 1, xlo : xhi + 1]
            vis = inside & (zz > sub_z)
            if not vis.any():
                continue
            sub_z[vis] = zz[vis]
            sh = (g * shade[i0] + u * shade[i1] + v * shade[i2])[vis]
            if tex is not None:
                tu = (g * uv[i0, 0] + u * uv[i1, 0] + v * uv[i2, 0])[vis] % 1.0
                tv = (g * uv[i0, 1] + u * uv[i1, 1] + v * uv[i2, 1])[vis] % 1.0
                tx = np.clip((tu * (tex.shape[1] - 1)).astype(np.int32), 0, tex.shape[1] - 1)
                ty = np.clip((tv * (tex.shape[0] - 1)).astype(np.int32), 0, tex.shape[0] - 1)
                col = (tex[ty, tx].astype(np.float32) * sh[:, None]).clip(0, 255).astype(np.uint8)
            else:
                col = (solid[None, :].astype(np.float32) * sh[:, None]).clip(0, 255).astype(np.uint8)
            sub_c = canvas[ylo : yhi + 1, xlo : xhi + 1]
            sub_c[vis] = col

    return Image.fromarray(canvas, "RGB")
