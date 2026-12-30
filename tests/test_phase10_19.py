"""Phase 10.19 tests: 30-image pilot dataset builder & YOLO data.yaml preparation."""

import tempfile
import unittest
from pathlib import Path

from tools import build_pilot_dataset, train_saree_yolo


class Phase1019Tests(unittest.TestCase):
    def test_pilot_dataset_and_yolo_prepare(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "pilot"
            summary = build_pilot_dataset.build_pilot(out, count=6)
            self.assertEqual(summary["count"], 6)
            self.assertTrue((out / "PROVENANCE.txt").is_file())
            self.assertEqual(len(list((out / "images").glob("*.png"))), 6)
            self.assertEqual(len(list((out / "masks").glob("*-mask.png"))), 6)
            self.assertEqual(len(list((out / "labels").glob("*.txt"))), 6)

            yaml_path = train_saree_yolo.prepare_dataset(out / "images", out / "labels", out)
            self.assertTrue(yaml_path.is_file())
            self.assertIn("full_saree", yaml_path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
