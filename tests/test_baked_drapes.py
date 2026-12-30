"""Optional Blender-baked drape GLB validation and safe fallback."""

import json
import unittest
from pathlib import Path
from unittest.mock import patch

from studio import tailor

STYLES = ("nivi", "seedha", "atpoure", "nauvari")


def spec_of(raw):
    end = 20 + int.from_bytes(raw[12:16], "little")
    return json.loads(raw[20:end])


class BakedDrapes(unittest.TestCase):
    def test_baked_glbs_keep_materials_uvs_and_finite_geometry(self):
        for style in STYLES:
            path = tailor.baked_drape(style)
            self.assertIsNotNone(path, style)
            raw = path.read_bytes()
            self.assertTrue(tailor.valid_drape_glb(raw), style)
            spec = spec_of(raw)
            names = {m["name"] for m in spec["materials"]}
            self.assertTrue(set(tailor.FABRIC_MATERIALS).issubset(names))
            for mesh in spec["meshes"]:
                prim = mesh["primitives"][0]
                self.assertIn("TEXCOORD_0", prim["attributes"])

    def test_invalid_glb_falls_back_to_generated_drapes(self):
        self.assertFalse(tailor.valid_drape_glb(b"not a glb"))
        base = (tailor.STAGE / "Dhaaga.glb").read_bytes()
        self.assertTrue(tailor.valid_drape_glb(base))
        self.assertFalse(tailor.valid_drape_glb(base[: len(base) // 2]))
        with patch.object(tailor, "DRAPE_DIR", Path("missing-drapes")):
            self.assertIsNone(tailor.baked_drape("nauvari"))
            generated = tailor.model(style="nauvari")
            self.assertTrue(tailor.valid_drape_glb(generated))

    def test_baked_nauvari_panels_differ_from_generated(self):
        baked = tailor.model(style="nauvari")
        baked_spec = spec_of(baked)
        baked_verts = {
            m["name"]: baked_spec["accessors"][m["primitives"][0]["attributes"]["POSITION"]]["count"]
            for m in baked_spec["meshes"]
        }
        with patch.object(tailor, "DRAPE_DIR", Path("missing-drapes")):
            generated = tailor.model(style="nauvari")
        gen_spec = spec_of(generated)
        gen_verts = {
            m["name"]: gen_spec["accessors"][m["primitives"][0]["attributes"]["POSITION"]]["count"]
            for m in gen_spec["meshes"]
        }
        self.assertNotEqual(baked_verts["Pallu"], gen_verts["Pallu"])
        self.assertNotEqual(baked_verts["Body"], gen_verts["Body"])
        fitted = tailor.model(style="nauvari", fit={"height": 180, "shoulder": 44})
        self.assertTrue(tailor.valid_drape_glb(fitted))


if __name__ == "__main__":
    unittest.main()
