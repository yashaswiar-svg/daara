"""Phase 10 Wave 1 tests: variant matching, CIEDE2000 colour fidelity, and GPU telemetry."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from studio import colour, gpu, products, store, webfetch
from studio.app import app


VARIANT_HTML = """<html><head><title>Kanjivaram Silk Saree</title>
<script type="application/ld+json">
{
  "@type": "ProductGroup",
  "name": "Kanjivaram Silk Saree",
  "hasVariant": [
    {"@type": "Product", "sku": "SKU-RED", "color": "Crimson Red", "image": "https://m.media-amazon.com/images/I/red-saree._SX300_.jpg"},
    {"@type": "Product", "sku": "SKU-GRN", "color": "Emerald Green", "image": "https://m.media-amazon.com/images/I/green-saree._SL1500_.jpg"}
  ]
}
</script></head><body></body></html>"""


class Phase10Wave1Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.enterContext(patch.object(products, "_previews", {}))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_variant_colour_and_sku_matching(self):
        meta = products.Metadata()
        meta.feed(VARIANT_HTML)
        meta.close()

        info_green, urls_green = products.base_fields(
            meta, "https://www.amazon.in/dp/B09ZLLDSDQ?color=Emerald%20Green"
        )
        self.assertEqual(info_green["sku"], "SKU-GRN")
        self.assertEqual(meta.variant_match, "exact")
        self.assertIn("https://m.media-amazon.com/images/I/green-saree._SL1500_.jpg", urls_green[0])

        info_uncertain, _ = products.base_fields(
            meta, "https://www.amazon.in/dp/B09ZLLDSDQ?color=Blue"
        )
        self.assertEqual(meta.variant_match, "uncertain")

    def test_ciede2000_identical_and_distinct(self):
        im_a = Image.new("RGB", (64, 64), (16, 128, 64))
        im_b = Image.new("RGB", (64, 64), (16, 128, 64))
        im_c = Image.new("RGB", (64, 64), (200, 30, 30))

        same = colour.compare_images_ciede2000(im_a, im_b)
        diff = colour.compare_images_ciede2000(im_a, im_c)
        self.assertLess(same["mean_delta_e_00"], 0.01)
        self.assertGreater(diff["mean_delta_e_00"], 30.0)

    def test_stage_shaders_removed_green_channel_zari_hack(self):
        stage = Path(__file__).resolve().parents[1] / "frontend" / "public" / "stage"
        glsl = (stage / "silk.glsl").read_text(encoding="utf-8")
        soft = (stage / "software.js").read_text(encoding="utf-8")
        self.assertNotIn("albedo.g", glsl)
        self.assertIn("lightMode", glsl)
        self.assertNotIn("cg > 72", soft)

    def test_gpu_telemetry_and_colour_check_endpoint(self):
        st = self.client.get("/api/status")
        self.assertEqual(st.status_code, 200)
        body = st.json()
        self.assertIn("gpu", body)
        self.assertIn("preset", body["gpu"])

        r = self.client.post("/api/sample/flat")
        self.assertEqual(r.status_code, 200)
        uid = r.json()["id"]
        chk = self.client.get(f"/api/photos/{uid}/colour-check")
        self.assertEqual(chk.status_code, 200, chk.text)
        metrics = chk.json()["metrics"]
        self.assertIn("mean_delta_e_00", metrics)
        self.assertGreaterEqual(metrics["mean_delta_e_00"], 0.0)


if __name__ == "__main__":
    unittest.main()
