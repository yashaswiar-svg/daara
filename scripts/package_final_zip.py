"""Phase 18.10: Packaging script for E:\\Dhaaga-Saree-Studio\\DHAAGA-FULL-PROJECT.zip.

Defaults to --dry-run (prints exact file count and estimated size without creating a ZIP).
Pass --build only after explicit user approval.
"""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT.parent / "DHAAGA-FULL-PROJECT.zip"

EXCLUDE_DIRS = {".git", ".venv", ".venv-vton", "node_modules", ".cache", "data", "__pycache__", ".pytest_cache"}
EXCLUDE_SUFFIXES = {".zip", ".sqlite", ".sqlite3", ".db", ".pyc", ".pyo", ".log"}
EXCLUDE_NAMES = {".env", "serviceAccountKey.json", "firebase-adminsdk.json"}


def collect_files(root: Path = ROOT) -> list[Path]:
    files: list[Path] = []
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel_parts = set(p.relative_to(root).parts)
        if rel_parts & EXCLUDE_DIRS:
            continue
        if p.suffix.lower() in EXCLUDE_SUFFIXES:
            continue
        if p.name in EXCLUDE_NAMES or p.name.startswith(".env.") and p.name != ".env.example":
            continue
        files.append(p)
    return files


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true", help="Create the final ZIP archive")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    args = ap.parse_args()

    files = collect_files()
    raw_bytes = sum(p.stat().st_size for p in files)
    glbs = [p for p in files if p.suffix.lower() == ".glb"]
    if not args.build:
        # GLBs are binary (already ~compressed by Draco/mesh packing), text/code compresses ~65%
        glb_bytes = sum(p.stat().st_size for p in glbs)
        other_bytes = raw_bytes - glb_bytes
        est_zip_mb = round((glb_bytes * 0.92 + other_bytes * 0.35) / 1048576, 2)
        print(
            json.dumps(
                {
                    "mode": "dry_run",
                    "target_zip": str(args.out),
                    "file_count": len(files),
                    "glb_count": len(glbs),
                    "raw_mb": round(raw_bytes / 1048576, 2),
                    "estimated_zip_mb": est_zip_mb,
                },
                indent=2,
            )
        )
        return

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in files:
            zf.write(p, Path("Dhaaga") / p.relative_to(ROOT))
    print(
        json.dumps(
            {
                "mode": "built",
                "target_zip": str(args.out),
                "file_count": len(files),
                "actual_zip_mb": round(args.out.stat().st_size / 1048576, 2),
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
