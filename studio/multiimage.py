"""Multi-image product understanding: quality ranking, variant check, and role assignment."""

import cv2 as cv
import numpy as np
from PIL import Image

from . import products, vision


def image_quality_score(im: Image.Image) -> float:
    """Measure sharpness (Laplacian variance) and resolution for ranking product photos."""
    small = vision.scaled(im, 512).convert("L")
    arr = np.asarray(small, dtype=np.float32)
    sharpness = float(cv.Laplacian(arr, cv.CV_32F).var())
    megapixels = (im.width * im.height) / 1_000_000.0
    return round(sharpness * 0.7 + min(megapixels, 6.0) * 40.0, 2)


def classify_photo_role(layout: str, parts: dict, analysis: dict) -> str:
    """Classify a verified saree photo into a garment role based on layout and detected regions."""
    if analysis.get("person_guided") or layout == "worn":
        return "draped_model"
    if parts.get("pallu", {}).get("box") and not parts.get("body", {}).get("box"):
        return "pallu_closeup"
    if parts.get("border", {}).get("box") and not parts.get("pallu", {}).get("box"):
        return "border_closeup"
    if parts.get("body", {}).get("box") and parts.get("border", {}).get("box") and parts.get("pallu", {}).get("box"):
        return "full_saree"
    return "body_pattern"


def analyse_multi_images(raw_images: list[bytes], min_similarity: float = 0.22) -> dict:
    """Analyse multiple photos of one product listing, keeping source index & box per part."""
    if not raw_images:
        raise ValueError("Provide at least one product image.")

    decoded = []
    for idx, raw in enumerate(raw_images[:5]):
        im, ext = vision.decode(raw)
        sig = products._image_signature(im)
        decoded.append(
            {
                "index": idx,
                "im": im,
                "ext": ext,
                "raw": raw,
                "sig": sig,
                "quality": image_quality_score(im),
            }
        )

    primary_sig = decoded[0]["sig"]
    verified = []
    rejected = []
    for item in decoded:
        sim = products._similarity(primary_sig, item["sig"])
        item["similarity"] = round(sim, 3)
        if item["index"] == 0 or sim >= min_similarity:
            verified.append(item)
        else:
            rejected.append({"index": item["index"], "similarity": item["similarity"], "reason": "variant_mismatch"})

    # Rank verified photos by quality and extract regions from each.
    verified.sort(key=lambda x: x["quality"], reverse=True)
    best_parts = {}
    photo_roles = []
    for item in verified:
        layout, parts, _, analysis = vision.locate_full(item["im"], "auto")
        role = classify_photo_role(layout, parts, analysis)
        photo_roles.append(
            {
                "index": item["index"],
                "role": role,
                "quality": item["quality"],
                "similarity": item["similarity"],
                "dimensions": [item["im"].width, item["im"].height],
            }
        )
        for part_name in ("border", "pallu", "body", "texture", "work"):
            part = parts.get(part_name)
            if not part or not part.get("box"):
                continue
            bx = part["box"]
            area_score = (bx[2] * bx[3]) / max(1, item["im"].width * item["im"].height)
            score = item["quality"] * (0.6 + min(area_score, 0.4))
            if part_name not in best_parts or score > best_parts[part_name]["score"]:
                best_parts[part_name] = {
                    "source_index": item["index"],
                    "source_role": role,
                    "source_size": [item["im"].width, item["im"].height],
                    "box": bx,
                    "state": part.get("state", "suggested"),
                    "review_status": "needs_review",
                    "score": round(score, 2),
                    "layout": layout,
                    "method": analysis.get("method", ""),
                }

    return {
        "primary_index": verified[0]["index"],
        "verified_indices": [v["index"] for v in verified],
        "photo_roles": photo_roles,
        "rejected": rejected,
        "components": best_parts,
    }
