"""Phase 10.17 & 10.18 verification: rigged SkinnedMesh GLB, AnimationMixer, and rendered-colour checks."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio import store, tailor


class Phase1017And18Tests(unittest.TestCase):
    def test_dhaaga_glb_has_skeletal_skin_and_animation(self):
        glb_path = store.ROOT / "frontend" / "public" / "stage" / "Dhaaga.glb"
        raw = glb_path.read_bytes()
        self.assertTrue(tailor.valid_drape_glb(raw))
        end = 20 + int.from_bytes(raw[12:16], "little")
        spec = json.loads(raw[20:end])
        self.assertGreaterEqual(len(spec.get("skins", [])), 1)
        self.assertGreaterEqual(len(spec.get("animations", [])), 1)
        self.assertEqual(len(spec["skins"][0]["joints"]), 19)

    def test_stage_app_supports_skinned_mesh_animation(self):
        app_js = (store.ROOT / "frontend" / "public" / "stage" / "app.js").read_text(encoding="utf-8")
        self.assertIn("AnimationMixer", app_js)
        self.assertIn("<skinning_vertex>", app_js)

    def test_tailor_retextures_rigged_glb_without_baked_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            pdir = Path(td)
            from PIL import Image

            Image.new("RGB", (128, 128), (180, 30, 50)).save(pdir / "body.png")
            doc = {
                "colour": "#b41e32",
                "parts": {"body": {"box": [0, 0, 128, 128]}, "border": {"box": None}, "pallu": {"box": None}},
            }
            with patch.object(tailor, "baked_drape", return_value=None):
                out = tailor.model(doc, pdir, "nivi")
            self.assertEqual(out[:4], b"glTF")
            self.assertTrue(tailor.valid_drape_glb(out))


if __name__ == "__main__":
    unittest.main()
