"""Measured vision benchmark: OpenCV vs optional YOLO weights on supplied images.

Usage:
    python tools/benchmark_vision.py img1.jpg img2.png --mask img1-mask.png ...
    python tools/benchmark_vision.py samples/*.png --truth-dir masks/ --out docs/evaluation.json --md-out docs/evaluation-report.md

Only reports measured wall-clock time and, when ground-truth masks are supplied,
IoU/Dice/precision/recall. Never estimates or invents accuracy numbers.
"""

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import cv2
import numpy as np
from PIL import Image

from studio import segmentation, vision

METRIC_KEYS = ("iou", "dice", "precision", "recall")


def measure(im, layout, repeat=1):
    times = []
    for _ in range(repeat):
        t = time.perf_counter()
        result = vision.locate_full(im, layout)
        times.append(time.perf_counter() - t)
    return {
        "seconds": round(sum(times) / len(times), 3),
        "method": result[3]["method"],
        "boxes": {k: v["box"] for k, v in result[1].items()},
        "states": {k: v["state"] for k, v in result[1].items()},
        "person_guided": bool(result[3].get("person_guided")),
    }


def truth_for(path, truth_dir):
    if not truth_dir:
        return None
    base = Path(path).stem
    for name in (base + "-mask.png", base + "-truth.png", base + ".mask.png", base + ".png"):
        candidate = Path(truth_dir) / name
        if candidate.is_file():
            return candidate
    return None


def load_truth(path, shape):
    truth = np.asarray(Image.open(path).convert("L")) > 127
    if truth.shape != shape:
        truth = cv2.resize(truth.astype("uint8"), (shape[1], shape[0]), interpolation=cv2.INTER_NEAREST) > 0
    return truth


def metrics_summary(rows):
    values = {
        k: [r["foreground_metrics"][k] for r in rows if "foreground_metrics" in r and k in r["foreground_metrics"]]
        for k in METRIC_KEYS
    }
    if not values["iou"]:
        return {"truth_paired_images": 0}
    return {
        "truth_paired_images": len(values["iou"]),
        "mean": {k: round(statistics.fmean(v), 4) for k, v in values.items()},
        "median": {k: round(statistics.median(v), 4) for k, v in values.items()},
    }


def baseline_delta(aggregate, baseline):
    base = (baseline or {}).get("aggregate") or {}
    if not base.get("truth_paired_images") or not aggregate.get("truth_paired_images"):
        return None
    return {
        "baseline_file": "supplied",
        "mean": {
            k: round(aggregate["mean"][k] - base["mean"][k], 4)
            for k in METRIC_KEYS
            if k in aggregate["mean"] and k in base.get("mean", {})
        },
    }


def markdown_report(report):
    agg = report["aggregate"]
    lines = [
        "# Dhaaga measured vision evaluation",
        "",
        "Generated " + report["generated"] + ".",
        "Reference source: " + report["reference_source"] + ".",
        "",
        "- Device: " + str(report["cuda"].get("name") or report["cuda"].get("backend")) + ".",
        "- Optional weights: `" + str(report["optional_weights"].get("yolo_kind", "none")) + "`.",
        "- Mean wall-clock time: " + str(report["mean_opencv_seconds"]) + " s/image.",
        "- Truth-paired images: " + str(agg["truth_paired_images"]) + ".",
        "",
        "| Image | Layout | Seconds | Person guided | IoU | Dice | Precision | Recall |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for row in report["images"]:
        m = row.get("foreground_metrics", {})
        cells = [str(round(m[k], 4)) if k in m else "—" for k in METRIC_KEYS]
        lines.append(
            f"| `{row['image']}` | {row['opencv']['method']} | {row['opencv']['seconds']} | "
            f"{row['opencv']['person_guided']} | " + " | ".join(cells) + " |"
        )
    if agg["truth_paired_images"]:
        lines += ["", "## Aggregate (truth-paired)", ""]
        for kind in ("mean", "median"):
            lines.append("- " + kind + ": " + ", ".join(f"{k}={agg[kind][k]}" for k in METRIC_KEYS) + ".")
    if report.get("baseline_delta"):
        lines += ["", "## Delta vs baseline", ""]
        lines.append("- mean: " + ", ".join(f"{k}={v}" for k, v in report["baseline_delta"]["mean"].items()) + ".")
    if not agg["truth_paired_images"]:
        lines += ["", "No ground-truth masks were supplied; no accuracy or IoU/Dice claim is made."]
    elif "NOT ground truth" in report["reference_source"]:
        lines += [
            "",
            "These masks are a frozen copy of the current estimator output; scores of 1.0 are self-comparison only and are NOT accuracy measurements.",
            "",
            "To measure real IoU/Dice/precision/recall, supply human-verified full-resolution PNG masks named `<image-stem>-mask.png` with `--truth-dir <dir>` (or paired `--mask` arguments) and pass `--baseline docs/evaluation-baseline.json` to compare against this frozen estimator.",
        ]
    return "\n".join(lines) + "\n"


def build_report(args):
    gpu = segmentation.cuda_info()
    weights = segmentation.status()
    truth_dir = Path(args.truth_dir) if args.truth_dir else None
    baseline = json.loads(Path(args.baseline).read_text(encoding="utf8")) if args.baseline else None
    rows = []
    for i, name in enumerate(args.images):
        raw = Path(name).read_bytes()
        im, _ = vision.decode(raw)
        row = {"image": name, "size": list(im.size), "opencv": measure(im, args.layout, args.repeat)}
        source = args.mask[i] if i < len(args.mask) else truth_for(name, truth_dir)
        if source:
            alpha = np.asarray(vision.foreground(im))[:, :, 3] > 127
            truth = load_truth(source, alpha.shape)
            row["foreground_metrics"] = segmentation.iou_dice(alpha, truth)
            row["truth_source"] = str(source)
        rows.append(row)
    aggregate = metrics_summary(rows)
    report = {
        "generated": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "reference_source": (
            args.reference_label
            if aggregate["truth_paired_images"]
            else "no ground-truth masks supplied (timing only; no accuracy claim)"
        ),
        "cuda": gpu,
        "optional_weights": {k: v for k, v in weights.items() if "weights" in k or "installed" in k or "yolo_kind" in k},
        "images": rows,
        "aggregate": aggregate,
        "mean_opencv_seconds": round(sum(r["opencv"]["seconds"] for r in rows) / len(rows), 3) if rows else 0,
    }
    delta = baseline_delta(aggregate, baseline)
    if delta:
        report["baseline_delta"] = delta
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("images", nargs="+", help="Saree photos to analyse")
    parser.add_argument("--repeat", type=int, default=1)
    parser.add_argument("--layout", choices=("auto", "flat", "worn"), default="auto")
    parser.add_argument("--mask", action="append", default=[], help="Optional ground-truth foreground mask paired by order with images")
    parser.add_argument("--truth-dir", default="", help="Directory with <image-stem>-mask.png ground-truth masks")
    parser.add_argument("--baseline", default="", help="Previous evaluation JSON to compute mean metric deltas")
    parser.add_argument("--reference-label", default="supplied masks (provenance not verified)", help="Provenance label recorded in the report")
    parser.add_argument("--out", default="", help="Write JSON report")
    parser.add_argument("--md-out", default="", help="Write Markdown report")
    args = parser.parse_args()
    report = build_report(args)
    text = json.dumps(report, indent=2)
    if args.out:
        Path(args.out).write_text(text + "\n", encoding="utf8")
    if args.md_out:
        Path(args.md_out).write_text(markdown_report(report), encoding="utf8")
    print(text)


if __name__ == "__main__":
    main()
