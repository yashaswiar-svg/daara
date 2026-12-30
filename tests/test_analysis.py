"""Original-pixel fidelity, foreground cutout and optional segmentation tests."""

import io
import unittest
from pathlib import Path
from unittest.mock import patch
import tempfile

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from studio import segmentation, store, vision
from studio.app import app


class Analysis(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(self.tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_cutout_keeps_exact_source_pixels(self):
        raw = (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes()
        doc = self.client.post(
            "/api/photos", files={"photo": ("flat.jpg", raw, "image/jpeg")}
        ).json()
        path = "/api/photos/" + doc["id"]
        r = self.client.get(path + "/mask")
        self.assertEqual(r.status_code, 200)
        cut = Image.open(io.BytesIO(r.content))
        full = Image.open(store.directory(doc["id"]) / "full.png")
        self.assertEqual(cut.mode, "RGBA")
        self.assertEqual(cut.size, full.size)
        c, f = np.asarray(cut), np.asarray(full.convert("RGB"))
        opaque = c[:, :, 3] == 255
        self.assertTrue(opaque.any())
        self.assertTrue((c[:, :, 3] == 0).any())
        self.assertTrue(np.array_equal(c[:, :, :3][opaque], f[opaque]))

    def test_status_reports_real_hardware_and_provider_table(self):
        data = self.client.get("/api/status").json()
        self.assertIn("cuda", data)
        self.assertIsInstance(data["cuda"]["available"], bool)
        self.assertGreaterEqual(len(data["providers"]), 10)
        self.assertTrue(any(row["live_tested"] for row in data["providers"]))
        self.assertTrue(
            all(row["live_tested"] == (row["checks"] > 0) for row in data["providers"])
        )
        seg = segmentation.status()
        self.assertIsInstance(seg["yolo_installed"], bool)
        if seg["yolo_weights"]:
            self.assertIn("not saree-part trained", seg["yolo_kind"])
        else:
            self.assertEqual(seg["yolo_kind"], "")

    def test_model_path_is_never_fabricated(self):
        im, _ = vision.decode((store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes())
        self.assertIsNone(segmentation.model_regions(im, "flat"))
        layout, regions, colour, meta = vision.locate_full(im, "flat")
        self.assertEqual(layout, "flat")
        self.assertIn("OpenCV", meta["method"])
        self.assertEqual(set(regions), set(vision.PARTS[1:]))

    def test_person_mask_stays_optional(self):
        im, _ = vision.decode((store.ROOT / "samples" / store.SAMPLES["worn"]).read_bytes())
        with patch.dict("os.environ", {"DHAAGA_YOLO_WEIGHTS": str(Path(self.tmp.name) / "missing.pt")}):
            self.assertIsNone(segmentation.person_mask(im))
            layout, _, _, meta = vision.locate_full(im, "worn")
        self.assertEqual(layout, "worn")
        self.assertFalse(meta["person_guided"])
        self.assertIn("OpenCV", meta["method"])

    def test_overlap_metrics(self):
        a = np.zeros((4, 4), np.uint8)
        b = np.zeros((4, 4), np.uint8)
        a[1:3, 1:3] = 1
        b[1:3, 2:4] = 1
        m = segmentation.iou_dice(a, b)
        self.assertAlmostEqual(m["iou"], 0.3333)
        self.assertAlmostEqual(m["dice"], 0.5)
        self.assertEqual(segmentation.iou_dice(a, a)["iou"], 1.0)
        self.assertEqual(segmentation.iou_dice(a, b)["recall"], 0.5)


if __name__ == "__main__":
    unittest.main()
