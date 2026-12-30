"""Find plausible fabric samples and always crop the unfiltered, oriented source."""

import io

import cv2 as cv
import numpy as np
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

cv.setNumThreads(2)
LIMIT = 16 * 1024**2
MAX_PIXELS = 24_000_000
PARTS = ("full", "border", "pallu", "body", "texture", "work")
LABELS = dict(
    zip(
        PARTS,
        (
            "Full photo",
            "Border",
            "Pallu",
            "Body pattern",
            "Fabric texture",
            "Embroidery / zari",
        ),
    )
)
TIPS = {
    "full": "The entire photograph, including any background.",
    "border": "Look for the long decorative strip along a fabric edge.",
    "pallu": "Check the decorative end, often draped over the shoulder.",
    "body": "Choose a repeat of the main field without skin or background.",
    "texture": "Check the visible surface. A photo cannot establish fibre type.",
    "work": "Check the dense ornament. A photo cannot verify metallic thread.",
}


def decode(raw):
    if not raw or len(raw) > LIMIT:
        raise ValueError("Choose a photo up to 16 MB.")
    try:
        with Image.open(io.BytesIO(raw)) as src:
            fmt = src.format
            if fmt not in {"JPEG", "PNG", "WEBP"} or getattr(src, "is_animated", False):
                raise ValueError("Use a single JPG, PNG or WebP photo.")
            if (
                min(src.size) < 128
                or max(src.size) > 12000
                or src.width * src.height > MAX_PIXELS
            ):
                raise ValueError(
                    "Each side must be 128–12,000 pixels. Maximum 24 megapixels."
                )
            im = ImageOps.exif_transpose(src)
            if "A" in im.getbands() or "transparency" in im.info:
                im = Image.alpha_composite(
                    Image.new("RGBA", im.size, "white"), im.convert("RGBA")
                )
            icc = im.info.get("icc_profile")
            if icc and len(icc) < 2_000_000:
                try:
                    im = ImageCms.profileToProfile(
                        im,
                        io.BytesIO(icc),
                        ImageCms.createProfile("sRGB"),
                        outputMode="RGB",
                    )
                except (ImageCms.PyCMSError, OSError, ValueError):
                    pass
            im = im.convert("RGB")
            im.info.clear()
            return im, {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}[fmt]
    except (
        UnidentifiedImageError,
        OSError,
        Image.DecompressionBombError,
        SyntaxError,
    ) as e:
        raise ValueError("That file could not be decoded. Choose a valid photo.") from e


def scaled(im, edge=800):
    scale = min(1, edge / max(im.size))
    return im.resize(
        tuple(max(1, round(d * scale)) for d in im.size), Image.Resampling.LANCZOS
    )


def asbox(box, w, h):
    """Clamp approximate xywh to an integer rectangle entirely on the photo."""
    x, y, a, b = (int(round(i)) for i in box)
    a, b = max(4, min(w, a)), max(4, min(h, b))
    return [min(w - a, max(0, x)), min(h - b, max(0, y)), a, b]


def foreground_mask(a, lab, bg, scatter, *, im=None, layout="auto", return_meta=False):
    """Estimate the saree silhouette from edge colour, rejecting busy frames."""
    from . import segmentation

    h, w = a.shape[:2]
    mask = np.ones((h, w), np.uint8)
    threshold = max(20, np.percentile(scatter, 72) * 1.5)
    if np.median(scatter) < 19:
        m = (np.linalg.norm(lab - bg, axis=2) > threshold).astype("uint8")
        m = cv.morphologyEx(m, cv.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        cs, _ = cv.findContours(m, cv.RETR_EXTERNAL, cv.CHAIN_APPROX_SIMPLE)
        if cs:
            c = max(cs, key=cv.contourArea)
            if 0.065 * w * h < cv.contourArea(c) < 0.98 * w * h:
                mask[:] = 0
                cv.drawContours(mask, [c], -1, 1, -1)
                mask = segmentation.refine_mask(mask, lab, bg, threshold)
    person_used = False
    if im is not None and layout != "flat":
        _, _, W, H = cv.boundingRect(mask)
        if layout == "worn" or W / max(1, H) <= 1.24:
            person = segmentation.person_mask(im)
            if person:
                pmask, _ = person
                if pmask.shape != mask.shape:
                    pmask = cv.resize(pmask, (w, h), interpolation=cv.INTER_NEAREST)
                mask = np.maximum(mask, pmask)
                person_used = True
    return (mask, person_used) if return_meta else mask


def foreground(im, edge=1000, layout="auto"):
    """Return an RGBA cutout: exact oriented source pixels plus an estimated alpha mask."""
    small = scaled(im, edge)
    a = np.asarray(small)
    lab = cv.cvtColor(a, cv.COLOR_RGB2LAB).astype("float32")
    rim = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    bg = np.median(rim, axis=0)
    mask = foreground_mask(a, lab, bg, np.linalg.norm(rim - bg, axis=1), im=small, layout=layout)
    alpha = cv.resize(mask * 255, im.size, interpolation=cv.INTER_LINEAR)
    out = im.convert("RGBA")
    out.putalpha(Image.fromarray(alpha))
    return out


def locate_full(im, layout="auto"):
    """Return (layout, regions, dominant_hex, analysis_meta)."""
    from . import segmentation

    small = scaled(im)
    a = np.asarray(small)
    h, w = a.shape[:2]
    lab = cv.cvtColor(a, cv.COLOR_RGB2LAB).astype("float32")
    gray = cv.cvtColor(a, cv.COLOR_RGB2GRAY)
    light = gray.astype("float32")
    rim = np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])
    bg = np.median(rim, axis=0)
    scatter = np.linalg.norm(rim - bg, axis=1)
    mask, person_used = foreground_mask(a, lab, bg, scatter, im=small, layout=layout, return_meta=True)
    skin = segmentation.skin_exclusion_mask(small, include_hands=person_used) if person_used else np.zeros((h, w), np.uint8)
    if person_used:
        cleaned = np.where(skin > 0, 0, mask).astype(np.uint8)
        if cleaned.sum() > 0.05 * w * h:
            mask = cleaned
    ox, oy, W, H = cv.boundingRect(mask)
    if W < 36 or H < 36:
        mask[:] = 1
        ox, oy, W, H = 0, 0, w, h
    # Learn the dominant textile colours from THIS image. LAB clustering keeps
    # saturated cloth separate from many low-saturation backdrops.
    chroma = np.linalg.norm(lab[:, :, 1:] - 128, axis=2)
    training = lab[mask > 0]
    training = training[:: max(1, len(training) // 14000)].copy()
    cv.setRNGSeed(2718)
    _, ids, centres = cv.kmeans(
        training,
        min(6, len(training)),
        None,
        (cv.TERM_CRITERIA_EPS + cv.TERM_CRITERIA_MAX_ITER, 18, 0.45),
        3,
        cv.KMEANS_PP_CENTERS,
    )
    weight = np.bincount(ids.ravel(), minlength=len(centres)) * (
        0.65 + np.minimum(1, np.linalg.norm(centres[:, 1:] - 128, axis=1) / 40)
    )
    base = centres[np.argmax(weight)]
    dist = np.linalg.norm((lab - base) * [0.46, 1, 1], axis=2)
    affinity = np.exp(-((dist / 39.0) ** 2))
    edge = np.minimum(
        1,
        cv.magnitude(cv.Sobel(light, cv.CV_32F, 1, 0), cv.Sobel(light, cv.CV_32F, 0, 1))
        / 154,
    )
    detail = np.minimum(1, np.abs(light - cv.GaussianBlur(light, (0, 0), 2.1)) / 30)
    rich = edge * 0.48 + detail * 0.37 + np.minimum(dist / 75, 1) * 0.15
    textile = mask * (0.57 + 0.32 * affinity + 0.11 * np.minimum(1, chroma / 42))
    fine = cv.absdiff(light, cv.GaussianBlur(light, (0, 0), 0.81))
    warm = ((lab[:, :, 2] > 141) & (light > 130) & (lab[:, :, 1] < 165)).astype(
        "float32"
    )
    fields = [
        cv.integral(f.astype("float32"), sdepth=cv.CV_64F)
        for f in [
            mask,
            textile,
            rich * mask,
            warm * mask,
            np.minimum(1, fine / 9) * mask,
            skin,
        ]
    ]

    def avg(f, b):
        x, y, dx, dy = b
        return (f[y + dy, x + dx] + f[y, x] - f[y, x + dx] - f[y + dy, x]) / (dx * dy)

    # Search the silhouette, not fixed fractions of the whole photograph.
    flat = layout == "flat" or (layout == "auto" and W / H > 1.24)
    layout = "flat" if flat else "worn"
    picks = {}

    def windows(dx, dy, yr, xr=(0.02, 0.98)):
        dx, dy = min(W, max(7, round(dx * W))), min(H, max(7, round(dy * H)))
        for y in np.unique(
            np.linspace(
                oy + yr[0] * H, max(oy + yr[0] * H, oy + yr[1] * H - dy), 16
            ).astype(int)
        ):
            for x in np.unique(
                np.linspace(
                    ox + xr[0] * W, max(ox + xr[0] * W, ox + xr[1] * W - dx), 24
                ).astype(int)
            ):
                yield asbox([x, y, dx, dy], w, h)

    def choose(k, options):
        best = -1e5
        for b in options:
            x, y, dx, dy = b
            X, Y = (x + dx / 2 - ox) / W, (y + dy / 2 - oy) / H
            area, cloth, orn, gold, micro, skin_frac = (avg(f, b) for f in fields)
            if person_used and skin_frac > 0.14:
                continue
            score = area * 2 + cloth - 8.0 * skin_frac
            if k == "border":
                score += (
                    3.15 * orn
                    + 0.5 * gold
                    + 1.36 * (Y if dx > dy else abs(X - 0.5) * 1.7)
                )
            elif k == "pallu":
                score += (
                    3.2 * orn
                    + (0.93 if flat else 0.43) * abs(X - 0.5) * 2
                    + 0.24 * gold
                )
            elif k == "body":
                score += (
                    1.9 * cloth
                    - abs(X - 0.46) * 0.75
                    - abs(Y - (0.47 if flat else 0.7)) * 0.63
                    - 0.78 * orn
                )
                if (
                    flat
                    and abs(X - (picks["pallu"][0] + picks["pallu"][2] / 2 - ox) / W)
                    < 0.25
                ):
                    score -= 1.1
            elif k == "work":
                score += 2.56 * orn + 1.35 * gold + 0.23 * micro
            elif k == "texture":
                score += 2.1 * cloth + 0.49 * micro - 1.31 * orn - 0.34 * abs(X - 0.49)
            if score > best:
                best = score
                picks[k] = b

    horizontal = list(
        windows(0.36 if flat else 0.52, 0.119 if flat else 0.075, (0.71, 0.997))
    )
    if flat:
        horizontal += list(windows(0.36, 0.115, (0.001, 0.22)))
    else:
        horizontal += list(windows(0.115, 0.30, (0.36, 0.93)))
    choose("border", horizontal)
    choose(
        "pallu",
        windows(
            0.264 if flat else 0.31,
            0.71 if flat else 0.34,
            (0.075, 0.93) if flat else (0.23, 0.88),
        ),
    )
    choose(
        "body",
        windows(
            0.241 if flat else 0.36,
            0.38 if flat else 0.204,
            (0.13, 0.835) if flat else (0.49, 0.87),
        ),
    )
    choose(
        "texture",
        windows(
            0.131 if flat else 0.23,
            0.17 if flat else 0.125,
            (0.19, 0.81) if flat else (0.42, 0.87),
        ),
    )
    choose(
        "work",
        windows(
            0.148 if flat else 0.225,
            0.192 if flat else 0.132,
            (0.03, 0.99) if flat else (0.24, 0.977),
        ),
    )
    result = {}
    for name, b in picks.items():
        x, y, dx, dy = b
        box = asbox(
            (
                x * im.width / w,
                y * im.height / h,
                dx * im.width / w,
                dy * im.height / h,
            ),
            *im.size,
        )
        low = avg(fields[0], b) < 0.8 or min(box[2:]) < 55
        if name in ("work", "pallu", "border"):
            low = low or avg(fields[2], b) < 0.095
        if name == "texture":
            low = low or avg(fields[4], b) < 0.023
        result[name] = {"box": box, "state": "check" if low else "suggested"}
    if "body" not in result:
        fallback_src = result.get("texture") or result.get("pallu") or result.get("border")
        if fallback_src and fallback_src.get("box"):
            result["body"] = {"box": list(fallback_src["box"]), "state": "check"}
    method = "OpenCV foreground + LAB scoring"
    if person_used:
        method = "YOLO person (COCO) + " + method
    model = segmentation.model_regions(im, layout)
    if model:
        _, detected, name = model
        for key, region in detected.items():
            if key in result:
                result[key] = region
        method = name + " + OpenCV fallback"
    rgb = cv.cvtColor(base.astype("uint8").reshape(1, 1, 3), cv.COLOR_LAB2RGB)[0, 0]
    meta = {
        "method": method,
        "cuda": segmentation.cuda_info(),
        "person_guided": person_used,
        "foreground_coverage": round(float(mask.mean()), 3),
    }
    return layout, result, "#%02x%02x%02x" % tuple(rgb), meta


def locate(im, layout="auto"):
    layout, result, colour, _ = locate_full(im, layout)
    return layout, result, colour


def crop(im, box):
    x, y, w, h = box
    return im.crop((x, y, x + w, y + h))


def clarity(photo):
    """An additional luminance-only unsharp mask. Never overwrites a source crop."""
    ycc = cv.cvtColor(np.array(photo), cv.COLOR_RGB2YCrCb)
    y = ycc[:, :, 0]
    ycc[:, :, 0] = cv.addWeighted(y, 1.6, cv.GaussianBlur(y, (0, 0), 1.35), -0.6, 0)
    return Image.fromarray(cv.cvtColor(ycc, cv.COLOR_YCrCb2RGB))
