"""Phase 16.2: Import manually supplied licensed saree datasets into E: without Roboflow API keys."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
from pathlib import Path

SAREE_CLASSES = (
    "full_saree",
    "upper_border",
    "lower_border",
    "pallu",
    "main_body",
    "blouse",
    "sleeves",
    "pleats",
    "zari",
    "embroidery",
    "motifs",
    "texture",
    "tassels",
    "background",
)

DEFAULT_ROOT = Path(os.getenv("DHAAGA_CACHE", str(Path(__file__).resolve().parents[2] / ".cache"))) / "saree-real"
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def import_local_folder(
    source_dir: Path,
    split: str = "train",
    license_name: str = "UNVERIFIED_CHECK_BEFORE_TRAINING",
    source_note: str = "manual_local_supply",
    dest_root: Path = DEFAULT_ROOT,
) -> dict:
    """Import images and matching .txt/.json labels with SHA-256 deduplication across splits."""
    if split not in ("raw", "train", "val", "test"):
        raise ValueError("split must be one of raw, train, val, test")
    if not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory not found: {source_dir}")

    for sub in ("raw", "train", "val", "test", "annotations"):
        (dest_root / sub).mkdir(parents=True, exist_ok=True)

    seen_hashes: set[str] = set()
    for sub in ("raw", "train", "val", "test"):
        for existing in (dest_root / sub).rglob("*"):
            if existing.is_file() and existing.suffix.lower() in IMAGE_EXTS:
                seen_hashes.add(_sha256(existing))

    imported = 0
    skipped_duplicates = 0
    for img in sorted(source_dir.rglob("*")):
        if not img.is_file() or img.suffix.lower() not in IMAGE_EXTS:
            continue
        digest = _sha256(img)
        if digest in seen_hashes:
            skipped_duplicates += 1
            continue
        seen_hashes.add(digest)
        target_img = dest_root / split / f"{digest[:12]}_{img.name}"
        shutil.copy2(img, target_img)
        for ext in (".txt", ".json"):
            lbl = img.with_suffix(ext)
            if lbl.is_file():
                shutil.copy2(lbl, target_img.with_suffix(ext))
        imported += 1

    prov = dest_root / "PROVENANCE.txt"
    with prov.open("a", encoding="utf-8") as f:
        f.write(
            f"split={split} imported={imported} skipped_duplicates={skipped_duplicates} "
            f"license={license_name} source={source_note}\n"
        )
    return {
        "split": split,
        "imported": imported,
        "skipped_duplicates": skipped_duplicates,
        "classes": len(SAREE_CLASSES),
        "dest_root": str(dest_root),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Import local licensed saree dataset without Roboflow API key.")
    ap.add_argument("source", type=Path, help="Folder containing saree images (and optional YOLO/COCO labels)")
    ap.add_argument("--split", default="train", choices=("raw", "train", "val", "test"))
    ap.add_argument("--license", default="UNVERIFIED_CHECK_BEFORE_TRAINING")
    ap.add_argument("--note", default="manual_local_supply")
    ap.add_argument("--dest", type=Path, default=DEFAULT_ROOT)
    args = ap.parse_args()
    print(import_local_folder(args.source, args.split, args.license, args.note, args.dest))


if __name__ == "__main__":
    main()
