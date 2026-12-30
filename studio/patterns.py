"""Pattern repeat estimation, border orientation, zari mask extraction, and dynamic UV sizing."""

import cv2 as cv
import numpy as np
from PIL import Image

from . import gpu


def estimate_repeat_unit(im: Image.Image) -> tuple[int, int]:
    """Estimate horizontal and vertical repeat period (px) using 1D autocorrelation."""
    gray = np.asarray(im.convert("L"), dtype=np.float32)
    h, w = gray.shape
    if min(h, w) < 32:
        return w, h

    def _period(signal: np.ndarray, size: int) -> int:
        sig = signal - signal.mean()
        if np.std(sig) < 1e-3:
            return size
        corr = np.correlate(sig, sig, mode="full")[len(sig) - 1 :]
        if corr[0] <= 0:
            return size
        corr = corr / corr[0]
        lo = max(12, size // 8)
        hi = max(lo + 1, int(size * 0.75))
        if hi >= len(corr):
            return size
        peak = lo + int(np.argmax(corr[lo:hi]))
        return peak if corr[peak] > 0.35 else size

    px = _period(gray.mean(axis=0), w)
    py = _period(gray.mean(axis=1), h)
    return px, py


def extract_zari_mask(im: Image.Image) -> Image.Image:
    """Extract likely metallic/zari thread mask using LAB luminance + warm chroma contrast."""
    rgb = np.asarray(im.convert("RGB"), dtype=np.uint8)
    lab = cv.cvtColor(rgb, cv.COLOR_RGB2Lab).astype(np.float32)
    L = lab[:, :, 0]
    a = lab[:, :, 1] - 128.0
    b = lab[:, :, 2] - 128.0
    # Gold zari: bright (L > 135) and warm yellow-gold (b > 14, not deep red).
    gold = np.clip((L - 135.0) / 65.0, 0.0, 1.0) * np.clip((b - 14.0) / 28.0, 0.0, 1.0)
    # Silver zari: very bright + low chroma (|a|,|b| < 12) with local edge contrast.
    chroma = np.hypot(a, b)
    edges = cv.Laplacian(L, cv.CV_32F)
    silver = np.clip((L - 185.0) / 50.0, 0.0, 1.0) * np.clip(1.0 - chroma / 16.0, 0.0, 1.0) * np.clip(np.abs(edges) / 25.0, 0.0, 1.0)
    mask = np.clip(np.maximum(gold, silver) * 255.0, 0, 255).astype(np.uint8)
    return Image.fromarray(mask, "L")


def perspective_rectify_quad(
    im: Image.Image, corners: list[list[float]], out_size: tuple[int, int] | None = None
) -> Image.Image:
    """Warp a 4-point quadrilateral region (TL, TR, BR, BL) to a flat rectangle."""
    if len(corners) != 4:
        raise ValueError("Provide exactly 4 corner points [x, y].")
    src = np.array(corners, dtype=np.float32)
    w_top = float(np.linalg.norm(src[1] - src[0]))
    w_bot = float(np.linalg.norm(src[2] - src[3]))
    h_left = float(np.linalg.norm(src[3] - src[0]))
    h_right = float(np.linalg.norm(src[2] - src[1]))
    w = out_size[0] if out_size else max(32, int(round(max(w_top, w_bot))))
    h = out_size[1] if out_size else max(32, int(round(max(h_left, h_right))))
    dst = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float32)
    mat = cv.getPerspectiveTransform(src, dst)
    arr = np.asarray(im.convert("RGB"))
    warped = cv.warpPerspective(arr, mat, (w, h), flags=cv.INTER_CUBIC)
    return Image.fromarray(warped, "RGB")


def dynamic_texture_sizes() -> dict[str, tuple[int, int, int, int]]:
    """Return (w, h, repeat_width, hem_height) scaled to the active GPU graphics preset."""
    scale = gpu.preset_config()["texture_scale"]
    def _s(v: int) -> int:
        return max(16, int(round(v * scale)))

    return {
        "Body": (_s(384), _s(1536), _s(384), _s(168)),
        "Wrap": (_s(640), _s(1280), _s(320), _s(96)),
        "Sleeve": (_s(384), _s(384), _s(192), _s(64)),
        "Pallu": (_s(640), _s(1536), _s(320), _s(92)),
    }
