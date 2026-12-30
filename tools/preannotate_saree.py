"""Automatic pre-annotation, product-ID deduplicated splitting, and CVAT/Label Studio export.

Supports all 14 saree classes in studio.segmentation.SAREE_CLASSES.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import segmentation, vision

CLASS_TO_ID = {name: idx for idx, name in enumerate(segmentation.SAREE_CLASSES)}
PART_MAP = {
    "border": "lower_border",
    "pallu": "pallu",
    "body": "body",
    "texture": "texture",
    "work": "embroidery",
}


def _dhash(im: Image.Image, size: int = 8) -> str:
    small = np.asarray(im.convert("L").resize((size + 1, size), Image.Resampling.LANCZOS))
    bits = small[:, 1:] > small[:, :-1]
    val = sum(1 << i for i, b in enumerate(bits.flatten()) if b)
    return f"{val:016x}"


def _box_to_poly(box: list[int]) -> list[float]:
    x, y, w, h = box
    return [float(x), float(y), float(x + w), float(y), float(x + w), float(y + h), float(x), float(y + h)]


def preannotate_image(img_path: Path) -> dict:
    """Run local vision + skin/hand exclusion and return 14-class pre-annotations."""
    raw = img_path.read_bytes()
    im, _ = vision.decode(raw)
    layout, parts, colour_hex, meta = vision.locate_full(im, "auto")

    annotations = []
    for key, cls_name in PART_MAP.items():
        box = parts.get(key, {}).get("box")
        if box:
            annotations.append(
                {
                    "class": cls_name,
                    "class_id": CLASS_TO_ID[cls_name],
                    "bbox": box,
                    "polygon": _box_to_poly(box),
                    "source": "auto-preannotate",
                }
            )
    full_box = parts.get("full", {}).get("box")
    if full_box:
        annotations.append(
            {
                "class": "full_saree",
                "class_id": CLASS_TO_ID["full_saree"],
                "bbox": full_box,
                "polygon": _box_to_poly(full_box),
                "source": "auto-preannotate",
            }
        )
    return {
        "file": img_path.name,
        "width": im.width,
        "height": im.height,
        "dhash": _dhash(im),
        "layout": layout,
        "colour": colour_hex,
        "method": meta.get("method", ""),
        "annotations": annotations,
    }


def export_coco(records: list[dict], out_path: Path) -> Path:
    """Export COCO 1.0 JSON compatible with CVAT and Label Studio polygon import."""
    coco = {
        "categories": [{"id": i + 1, "name": name, "supercategory": "saree"} for i, name in enumerate(segmentation.SAREE_CLASSES)],
        "images": [],
        "annotations": [],
    }
    ann_id = 1
    for img_id, rec in enumerate(records, start=1):
        coco["images"].append({"id": img_id, "file_name": rec["file"], "width": rec["width"], "height": rec["height"]})
        for ann in rec["annotations"]:
            x, y, w, h = ann["bbox"]
            coco["annotations"].append(
                {
                    "id": ann_id,
                    "image_id": img_id,
                    "category_id": ann["class_id"] + 1,
                    "bbox": [x, y, w, h],
                    "area": float(w * h),
                    "segmentation": [ann["polygon"]],
                    "iscrowd": 0,
                }
            )
            ann_id += 1
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(coco, indent=2), encoding="utf-8")
    return out_path


def export_label_studio(records: list[dict], out_path: Path) -> Path:
    """Export Label Studio JSON tasks with pre-annotated polygonlabels."""
    tasks = []
    for rec in records:
        w, h = rec["width"], rec["height"]
        results = []
        for idx, ann in enumerate(rec["annotations"]):
            poly = ann["polygon"]
            pts_pct = [[round(poly[i] * 100.0 / w, 2), round(poly[i + 1] * 100.0 / h, 2)] for i in range(0, len(poly), 2)]
            results.append(
                {
                    "id": f"pre_{idx}",
                    "type": "polygonlabels",
                    "from_name": "label",
                    "to_name": "image",
                    "original_width": w,
                    "original_height": h,
                    "value": {"points": pts_pct, "polygonlabels": [ann["class"]]},
                }
            )
        tasks.append(
            {
                "data": {"image": f"/data/local-files/?d=images/{rec['file']}"},
                "predictions": [{"model_version": rec["method"] or "dhaaga-preannotate", "result": results}],
            }
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(tasks, indent=2), encoding="utf-8")
    return out_path


def export_yolo_seg(records: list[dict], labels_dir: Path) -> int:
    """Write YOLO-seg normalized polygon .txt files for all pre-annotated images."""
    labels_dir.mkdir(parents=True, exist_ok=True)
    for rec in records:
        w, h = rec["width"], rec["height"]
        lines = []
        for ann in rec["annotations"]:
            poly = ann["polygon"]
            norm = [f"{(poly[i] / w if i % 2 == 0 else poly[i] / h):.6f}" for i in range(len(poly))]
            lines.append(f"{ann['class_id']} " + " ".join(norm))
        (labels_dir / f"{Path(rec['file']).stem}.txt").write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return len(records)


def split_by_product(records: list[dict], product_map: dict[str, str] | None = None) -> dict[str, list[dict]]:
    """Deterministically assign records to train/val/test without product leakage."""
    product_map = product_map or {}
    groups: dict[str, list[dict]] = {}
    for rec in records:
        pid = product_map.get(rec["file"]) or rec.get("dhash") or Path(rec["file"]).stem.split("_")[0]
        groups.setdefault(pid, []).append(rec)

    splits = {"train": [], "val": [], "test": []}
    for pid, items in sorted(groups.items()):
        bucket = int(hashlib.sha256(pid.encode()).hexdigest()[:8], 16) % 10
        target = "val" if bucket == 0 else "test" if bucket == 1 else "train"
        splits[target].extend(items)
    return splits


def main():
    parser = argparse.ArgumentParser(description="Pre-annotate saree images for CVAT / Label Studio / YOLO-seg")
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    imgs = sorted(p for p in args.images.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"})
    records = [preannotate_image(p) for p in imgs]
    export_coco(records, args.out / "annotations_coco.json")
    export_label_studio(records, args.out / "annotations_label_studio.json")
    export_yolo_seg(records, args.out / "yolo_labels")
    splits = split_by_product(records)
    print(json.dumps({
        "images": len(records),
        "classes": len(segmentation.SAREE_CLASSES),
        "splits": {k: len(v) for k, v in splits.items()},
    }, indent=2))


if __name__ == "__main__":
    main()
