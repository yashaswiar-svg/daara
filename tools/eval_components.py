"""Per-component segmentation evaluation (IoU, Dice, precision, recall, failure cases)."""

import argparse
import json
import sys
from pathlib import Path

import cv2 as cv
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import segmentation


def _yolo_txt_to_masks(txt_path: Path, width: int, height: int) -> dict[str, np.ndarray]:
    masks: dict[str, np.ndarray] = {}
    if not txt_path.is_file():
        return masks
    for line in txt_path.read_text(encoding="utf-8").splitlines():
        parts = line.strip().split()
        if len(parts) < 7:
            continue
        cls_id = int(parts[0])
        if not 0 <= cls_id < len(segmentation.SAREE_CLASSES):
            continue
        cls_name = segmentation.SAREE_CLASSES[cls_id]
        coords = np.array([float(v) for v in parts[1:]], dtype=np.float32).reshape(-1, 2)
        coords[:, 0] *= width
        coords[:, 1] *= height
        canvas = masks.setdefault(cls_name, np.zeros((height, width), dtype=np.uint8))
        cv.fillPoly(canvas, [np.round(coords).astype(np.int32)], 1)
    return masks


def evaluate_pairs(
    pred_dir: Path, truth_dir: Path, image_sizes: dict[str, tuple[int, int]]
) -> dict:
    """Compare predicted YOLO-seg .txt polygons against ground-truth .txt polygons per class."""
    per_class: dict[str, list[dict]] = {name: [] for name in segmentation.SAREE_CLASSES}
    failures: list[dict] = []

    for stem, (w, h) in sorted(image_sizes.items()):
        gt_masks = _yolo_txt_to_masks(truth_dir / f"{stem}.txt", w, h)
        pr_masks = _yolo_txt_to_masks(pred_dir / f"{stem}.txt", w, h)
        for cls_name, gt in gt_masks.items():
            pr = pr_masks.get(cls_name, np.zeros((h, w), dtype=np.uint8))
            metrics = segmentation.iou_dice(pr, gt)
            per_class[cls_name].append(metrics)
            if metrics["iou"] < 0.5:
                failures.append({"image": stem, "class": cls_name, **metrics})

    summary = {}
    for cls_name, rows in per_class.items():
        if not rows:
            continue
        summary[cls_name] = {
            "samples": len(rows),
            "mean_iou": round(float(np.mean([r["iou"] for r in rows])), 4),
            "mean_dice": round(float(np.mean([r["dice"] for r in rows])), 4),
            "mean_precision": round(float(np.mean([r["precision"] for r in rows])), 4),
            "mean_recall": round(float(np.mean([r["recall"] for r in rows])), 4),
        }
    return {"per_class": summary, "failures": failures}


def main():
    parser = argparse.ArgumentParser(description="Evaluate per-component saree segmentation")
    parser.add_argument("--images", type=Path, required=True)
    parser.add_argument("--pred-labels", type=Path, required=True)
    parser.add_argument("--truth-labels", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    from PIL import Image

    sizes = {}
    for p in sorted(args.images.iterdir()):
        if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
            with Image.open(p) as im:
                sizes[p.stem] = im.size
    report = evaluate_pairs(args.pred_labels, args.truth_labels, sizes)
    text = json.dumps(report, indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
