"""Phase 10 Wave 2 tests: 14-class segmentation, multi-image analysis, pattern/zari, LAB recolouring."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from studio import multiimage, patterns, products, segmentation, store, webfetch
from studio.app import app
from studio.design import editing
from tools import train_saree_yolo


class Phase10Wave2Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.enterContext(patch.object(products, "_previews", {}))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_saree_classes_and_skin_exclusion(self):
        self.assertEqual(len(segmentation.SAREE_CLASSES), 14)
        self.assertIn("upper_border", segmentation.SAREE_CLASSES)
        self.assertIn("lower_border", segmentation.SAREE_CLASSES)
        im = Image.new("RGB", (128, 128), (150, 20, 40))
        mask = segmentation.skin_exclusion_mask(im)
        self.assertEqual(mask.shape, (128, 128))
        self.assertEqual(mask.dtype, np.uint8)

    def test_dataset_prepare_workflow(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            imgs = root / "images"
            lbls = root / "labels"
            out = root / "out"
            imgs.mkdir()
            lbls.mkdir()
            Image.new("RGB", (160, 160), (120, 20, 30)).save(imgs / "s1.png")
            (lbls / "s1.txt").write_text("4 0.1 0.1 0.9 0.1 0.9 0.9 0.1 0.9\n", encoding="utf-8")
            yaml_path = train_saree_yolo.prepare_dataset(imgs, lbls, out)
            self.assertTrue(yaml_path.is_file())
            self.assertIn("upper_border", yaml_path.read_text(encoding="utf-8"))

    def test_multi_image_analysis_and_variant_rejection(self):
        flat = (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes()
        # Different colour image (solid bright blue) should be rejected as variant mismatch.
        blue_buf = io.BytesIO()
        Image.new("RGB", (256, 256), (10, 40, 240)).save(blue_buf, "PNG")
        res = multiimage.analyse_multi_images([flat, blue_buf.getvalue()])
        self.assertEqual(res["verified_indices"], [0])
        self.assertEqual(len(res["rejected"]), 1)
        self.assertIn("body", res["components"])
        self.assertEqual(res["components"]["body"]["source_index"], 0)

    def test_pattern_repeat_and_zari_mask(self):
        # Create a 128x128 periodic striped image (period 16 px) + bright gold patch.
        arr = np.zeros((128, 128, 3), dtype=np.uint8)
        arr[:, :, 0] = 140
        for x in range(0, 128, 16):
            arr[:, x : x + 4] = [235, 205, 95]
        im = Image.fromarray(arr, "RGB")
        px, _ = patterns.estimate_repeat_unit(im)
        self.assertIn(px, (16, 32, 48, 64))
        zari = np.asarray(patterns.extract_zari_mask(im))
        self.assertGreater(int(zari[:, 0:4].mean()), int(zari[:, 6:12].mean()))

    def test_lab_recolour_preserves_unselected_and_gold_zari(self):
        arr = np.full((64, 64, 3), [170, 25, 45], dtype=np.uint8)
        arr[10:20, 10:20] = [235, 200, 80]  # Gold zari motif inside selection
        im = Image.fromarray(arr, "RGB")
        mask = np.zeros((64, 64), dtype=np.uint8)
        mask[5:40, 5:40] = 1
        out, used, changed = editing.edit_rgb(
            im, mask, "recolour", {"tint": "#1B6B3A", "strength": 0.85, "preserve_zari": True}
        )
        self.assertGreater(changed, 0)
        # Unselected region 100% preserved
        np.testing.assert_array_equal(out[0:4, 0:4], arr[0:4, 0:4])
        # Body shifted toward green
        self.assertGreater(int(out[30, 30, 1]), int(out[30, 30, 0]))
        # Gold zari stays warm/yellowish (R > G/2 and B < R)
        self.assertGreater(int(out[15, 15, 0]), int(out[15, 15, 2]))


if __name__ == "__main__":
    unittest.main()
