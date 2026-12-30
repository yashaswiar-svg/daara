"""Dataset preparation, validation, training and evaluation for 14-class saree YOLO-seg.

Usage:
  python tools/train_saree_yolo.py prepare --images data/labelled/images --labels data/labelled/labels --out E:/Dhaaga-Saree-Studio/.cache/saree-dataset
  python tools/train_saree_yolo.py train --data E:/Dhaaga-Saree-Studio/.cache/saree-dataset/data.yaml --epochs 60
  python tools/train_saree_yolo.py eval --weights models/saree-yolo.pt --data E:/Dhaaga-Saree-Studio/.cache/saree-dataset/data.yaml
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from studio import gpu, segmentation


def prepare_dataset(images_dir: Path, labels_dir: Path, out_dir: Path) -> Path:
    """Validate paired YOLO-seg polygon labels and write a data.yaml config."""
    if not images_dir.is_dir() or not labels_dir.is_dir():
        raise FileNotFoundError("Both --images and --labels directories must exist.")
    out_dir.mkdir(parents=True, exist_ok=True)
    imgs = sorted(
        p for p in images_dir.iterdir() if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )
    paired = [p for p in imgs if (labels_dir / f"{p.stem}.txt").is_file()]
    if not paired:
        raise ValueError("No matching image + YOLO-seg .txt label pairs found.")

    yaml_path = out_dir / "data.yaml"
    names_block = "\n".join(f"  {i}: {name}" for i, name in enumerate(segmentation.SAREE_CLASSES))
    yaml_path.write_text(
        f"path: {out_dir.resolve().as_posix()}\n"
        f"train: {images_dir.resolve().as_posix()}\n"
        f"val: {images_dir.resolve().as_posix()}\n"
        f"names:\n{names_block}\n",
        encoding="utf-8",
    )
    summary = {"total_images": len(imgs), "paired_labels": len(paired), "yaml": str(yaml_path)}
    (out_dir / "dataset_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return yaml_path


def train_model(data_yaml: Path, base_weights: str, epochs: int, imgsz: int, batch: int) -> Path:
    """Train a saree-component YOLO segmentation model on GPU (or CPU fallback)."""
    from ultralytics import YOLO

    gpu.configure_env_caches()
    device = 0 if segmentation.cuda_info()["available"] else "cpu"
    model = YOLO(base_weights)
    results = model.train(
        data=str(data_yaml),
        epochs=epochs,
        imgsz=imgsz,
        batch=batch,
        device=device,
        project=str(gpu.cache_dir() / "yolo-runs"),
        name="saree-seg",
    )
    best = Path(results.save_dir) / "weights" / "best.pt"
    return best


def eval_model(weights: Path, data_yaml: Path) -> dict:
    """Run real validation metrics on a labelled dataset; never fabricates scores."""
    from ultralytics import YOLO

    device = 0 if segmentation.cuda_info()["available"] else "cpu"
    metrics = YOLO(str(weights)).val(data=str(data_yaml), device=device)
    return {
        "weights": str(weights),
        "box_map50": float(metrics.box.map50),
        "mask_map50": float(metrics.seg.map50) if getattr(metrics, "seg", None) else 0.0,
    }


def main():
    parser = argparse.ArgumentParser(description="Dhaaga 14-class Saree YOLO-seg workflow")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prepare")
    p_prep.add_argument("--images", type=Path, required=True)
    p_prep.add_argument("--labels", type=Path, required=True)
    p_prep.add_argument("--out", type=Path, default=gpu.cache_dir() / "saree-dataset")

    p_train = sub.add_parser("train")
    p_train.add_argument("--data", type=Path, required=True)
    p_train.add_argument("--base", default=str(ROOT / "models" / "yolov8n-seg.pt"))
    p_train.add_argument("--epochs", type=int, default=60)
    p_train.add_argument("--imgsz", type=int, default=640)
    p_train.add_argument("--batch", type=int, default=8)

    p_eval = sub.add_parser("eval")
    p_eval.add_argument("--weights", type=Path, default=ROOT / "models" / "saree-yolo.pt")
    p_eval.add_argument("--data", type=Path, required=True)

    args = parser.parse_args()
    if args.cmd == "prepare":
        print(json.dumps({"data_yaml": str(prepare_dataset(args.images, args.labels, args.out))}))
    elif args.cmd == "train":
        print(json.dumps({"best_weights": str(train_model(args.data, args.base, args.epochs, args.imgsz, args.batch))}))
    elif args.cmd == "eval":
        print(json.dumps(eval_model(args.weights, args.data), indent=2))


if __name__ == "__main__":
    main()
