"""Phase 10.24 tests: automatic input classification & isolated draped reference."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from studio import classify, drape_ref, store, tailor
from studio.app import app


def _make_synthetic_flat_saree(path: Path) -> None:
    im = Image.new("RGB", (600, 800), (165, 28, 42))
    draw = ImageDraw.Draw(im)
    # Gold border at top and bottom
    draw.rectangle([0, 0, 599, 70], fill=(205, 165, 58))
    draw.rectangle([0, 720, 599, 799], fill=(205, 165, 58))
    # Pallu motif block on the right
    draw.rectangle([420, 75, 595, 715], fill=(140, 20, 35))
    for y in range(100, 700, 60):
        draw.ellipse([460, y, 540, y + 35], fill=(215, 178, 72))
    im.save(path, "PNG")


class Phase1024Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)
        self.enterContext(patch.object(store, "DATA", self.tmp_path))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_classify_input_variants(self):
        flat_path = self.tmp_path / "flat.png"
        _make_synthetic_flat_saree(flat_path)
        with Image.open(flat_path) as im:
            res_flat = classify.classify_input(im)
            self.assertIn(res_flat["input_type"], classify.INPUT_TYPES)
            self.assertEqual(res_flat["person_count"], 0)
            self.assertEqual(res_flat["recommended_pipeline"], "mode_b_draped_ref")

            res_hint = classify.classify_input(im, layout_hint="closeup")
            self.assertEqual(res_hint["input_type"], "closeup")

        model_path = store.ROOT / "samples" / "Model_Neutral.png"
        with Image.open(model_path) as im:
            res_worn = classify.classify_input(im)
            self.assertEqual(res_worn["person_count"], 1)
            self.assertIn(res_worn["input_type"], ("worn", "catalogue", "draped"))

    def test_classify_endpoint_returns_classification(self):
        r = self.client.post("/api/sample/flat")
        self.assertEqual(r.status_code, 200)
        uid = r.json()["id"]

        res = self.client.get(f"/api/photos/{uid}/classify")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertIn("input_type", body)
        self.assertIn("supported_types", body)
        self.assertIn("recommended_pipeline", body)

    def test_isolated_drape_reference_has_saree_and_no_mannequin_head(self):
        pdir = self.tmp_path / "photo_dir"
        pdir.mkdir(parents=True, exist_ok=True)
        flat_path = pdir / "original.png"
        _make_synthetic_flat_saree(flat_path)
        with Image.open(flat_path) as im:
            im.crop((0, 75, 415, 715)).save(pdir / "body.png", "PNG")
            im.crop((0, 0, 599, 70)).save(pdir / "border.png", "PNG")
            im.crop((420, 75, 595, 715)).save(pdir / "pallu.png", "PNG")
            im.crop((0, 75, 180, 260)).save(pdir / "blouse.png", "PNG")
        doc = {
            "id": "synth_test",
            "name": "Arbitrary Royal Crimson Saree",
            "width": 600,
            "height": 800,
            "layout": "flat_lay",
            "parts": {
                "body": {"box": [0, 75, 415, 715]},
                "border": {"box": [0, 0, 599, 70]},
                "pallu": {"box": [420, 75, 595, 715]},
                "blouse": {"box": [0, 75, 180, 260]},
            },
            "colour": "#a51c2a",
            "palette": {"primary": "#a51c2a", "zari": "#cda53a"},
        }
        with patch.object(tailor, "valid_drape_glb", return_value=None):
            rendered = drape_ref.render_isolated_drape_reference(doc, pdir, style="nivi", out_size=(576, 768))

        self.assertEqual(rendered.size, (576, 768))
        # Top margin (y=4..18) is uniform background (no mannequin head) and no head/skin meshes are included
        for bad in ("Head", "Face", "Hair", "Skin", "Hand", "Neck"):
            self.assertNotIn(bad, drape_ref.SAREE_ONLY_MESHES)
        head_crop = rendered.crop((260, 4, 316, 18)).convert("RGB")
        extrema = head_crop.getextrema()
        for lo, hi in extrema:
            self.assertLessEqual(hi - lo, 2)

        # Mid-body draped saree region must contain non-background pixels
        body_crop = rendered.crop((180, 280, 396, 560)).convert("RGB")
        body_extrema = body_crop.getextrema()
        self.assertTrue(any((hi - lo) > 20 for lo, hi in body_extrema))


if __name__ == "__main__":
    unittest.main()
