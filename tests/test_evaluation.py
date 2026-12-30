"""Measured evaluation harness tests: honest provenance, aggregation and truth pairing."""

import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from tools import benchmark_vision as bench


class Evaluation(unittest.TestCase):
    def test_aggregate_metrics_and_baseline_delta(self):
        rows = [
            {"foreground_metrics": {"iou": 0.5, "dice": 0.6667, "precision": 0.5, "recall": 1.0}},
            {"foreground_metrics": {"iou": 0.8, "dice": 0.8889, "precision": 1.0, "recall": 0.8}},
        ]
        agg = bench.metrics_summary(rows)
        self.assertEqual(agg["truth_paired_images"], 2)
        self.assertAlmostEqual(agg["mean"]["iou"], 0.65, places=4)
        self.assertAlmostEqual(agg["median"]["iou"], 0.65, places=4)
        baseline = {"aggregate": {"truth_paired_images": 2, "mean": {"iou": 0.6, "dice": 0.7, "precision": 0.7, "recall": 0.9}}}
        delta = bench.baseline_delta(agg, baseline)
        self.assertAlmostEqual(delta["mean"]["iou"], 0.05, places=4)

    def test_truth_dir_pairing_and_resize(self):
        with self.temp_dir() as tmp:
            mask = tmp / "photo-mask.png"
            Image.fromarray((np.ones((16, 16), np.uint8) * 255)).save(mask)
            self.assertEqual(bench.truth_for("folder/photo.jpg", tmp), mask)
            self.assertIsNone(bench.truth_for("folder/other.jpg", tmp))
            truth = bench.load_truth(mask, (32, 64))
            self.assertEqual(truth.shape, (32, 64))
            self.assertTrue(truth.all())

    def test_markdown_warns_on_self_regression_baseline(self):
        report = {
            "generated": "2026-12-28T00:00:00Z",
            "reference_source": "frozen current estimator output (self-regression only; NOT ground truth)",
            "cuda": {"name": "RTX 3060"},
            "optional_weights": {"yolo_kind": "generic COCO"},
            "mean_opencv_seconds": 0.7,
            "aggregate": {"truth_paired_images": 1, "mean": {k: 1.0 for k in bench.METRIC_KEYS}, "median": {k: 1.0 for k in bench.METRIC_KEYS}},
            "images": [
                {
                    "image": "samples/x.jpg",
                    "opencv": {"method": "OpenCV foreground + LAB scoring", "seconds": 0.7, "person_guided": False},
                    "foreground_metrics": {k: 1.0 for k in bench.METRIC_KEYS},
                }
            ],
        }
        text = bench.markdown_report(report)
        self.assertIn("NOT accuracy measurements", text)
        self.assertIn("--truth-dir", text)

    def test_build_report_without_masks_makes_no_accuracy_claim(self):
        raw = (Path(__file__).resolve().parents[1] / "samples" / "Crimson-weave.jpg").read_bytes()
        with self.temp_dir() as tmp:
            sample = tmp / "Crimson-weave.jpg"
            sample.write_bytes(raw)
            report = bench.build_report(
                type("Args", (), {
                    "images": [str(sample)],
                    "repeat": 1,
                    "layout": "auto",
                    "mask": [],
                    "truth_dir": "",
                    "baseline": "",
                    "reference_label": "supplied masks (provenance not verified)",
                })()
            )
            self.assertEqual(report["aggregate"]["truth_paired_images"], 0)
            self.assertIn("no accuracy claim", report["reference_source"])
            self.assertIn("no accuracy or IoU/Dice claim", bench.markdown_report(report))

    def temp_dir(self):
        import tempfile
        from contextlib import contextmanager

        @contextmanager
        def ctx():
            with tempfile.TemporaryDirectory() as name:
                yield Path(name)

        return ctx()


if __name__ == "__main__":
    unittest.main()
