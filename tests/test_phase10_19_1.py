"""Phase 10.19.1 tests: pre-annotation, CVAT/Label Studio export, product split, per-component eval."""

import json
import tempfile
import unittest
from pathlib import Path

from studio import segmentation, store
from tools import build_pilot_dataset, eval_components, preannotate_saree


class Phase10191Tests(unittest.TestCase):
    def test_preannotate_exports_coco_labelstudio_and_yolo(self):
        with tempfile.TemporaryDirectory() as td:
            out = Path(td)
            sample = store.ROOT / "samples" / store.SAMPLES["flat"]
            rec = preannotate_saree.preannotate_image(sample)
            self.assertTrue(rec["annotations"])

            coco = preannotate_saree.export_coco([rec], out / "coco.json")
            ls = preannotate_saree.export_label_studio([rec], out / "ls.json")
            n = preannotate_saree.export_yolo_seg([rec], out / "yolo")
            self.assertEqual(n, 1)

            coco_data = json.loads(coco.read_text(encoding="utf-8"))
            self.assertEqual(len(coco_data["categories"]), len(segmentation.SAREE_CLASSES))
            ls_data = json.loads(ls.read_text(encoding="utf-8"))
            self.assertTrue(ls_data[0]["predictions"][0]["result"])

    def test_split_by_product_prevents_leakage(self):
        records = [
            {"file": "a1.png", "dhash": "1111"},
            {"file": "a2.png", "dhash": "2222"},
            {"file": "b1.png", "dhash": "3333"},
        ]
        pmap = {"a1.png": "PROD_A", "a2.png": "PROD_A", "b1.png": "PROD_B"}
        splits = preannotate_saree.split_by_product(records, pmap)
        a_splits = [k for k, v in splits.items() if any(r["file"].startswith("a") for r in v)]
        self.assertEqual(len(a_splits), 1)

    def test_per_component_evaluation_iou_and_failures(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            summary = build_pilot_dataset.build_pilot(root, count=3)
            imgs = {p.stem: (640, 480) for p in (root / "images").glob("*.png")}
            # Compare truth against itself -> 1.0 IoU across all present classes, 0 failures
            res = eval_components.evaluate_pairs(root / "labels", root / "labels", imgs)
            self.assertEqual(res["per_class"]["full_saree"]["mean_iou"], 1.0)
            self.assertEqual(res["per_class"]["body"]["mean_iou"], 1.0)
            self.assertEqual(res["failures"], [])


if __name__ == "__main__":
    unittest.main()
