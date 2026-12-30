"""Phase 10 Wave 4 tests: 12 fabric presets and 15 researched cultural drapes."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import drapes, fabrics, store
from studio.app import app


class Phase10Wave4Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_twelve_fabrics_and_fifteen_drapes_endpoints(self):
        rf = self.client.get("/api/fabrics")
        self.assertEqual(rf.status_code, 200)
        flist = rf.json()["fabrics"]
        self.assertEqual(len(flist), 12)
        self.assertTrue(all(f["estimated"] for f in flist))

        rd = self.client.get("/api/drapes")
        self.assertEqual(rd.status_code, 200)
        dlist = rd.json()["drapes"]
        self.assertEqual(len(dlist), 15)
        for d in dlist:
            self.assertTrue(d["region"])
            self.assertTrue(d["source_reference"])

    def test_all_fifteen_drapes_generate_valid_glbs(self):
        r = self.client.post("/api/sample/flat")
        self.assertEqual(r.status_code, 200)
        uid = r.json()["id"]
        for style in drapes.CULTURAL_DRAPES:
            with self.subTest(style=style):
                glb = self.client.get(f"/api/photos/{uid}/model/{style}")
                self.assertEqual(glb.status_code, 200, style)
                self.assertEqual(glb.content[:4], b"glTF")

    def test_stage_exposes_all_drapes_and_fabrics(self):
        stage = Path(__file__).resolve().parents[1] / "frontend" / "public" / "stage"
        html = (stage / "index.html").read_text(encoding="utf-8")
        glsl = (stage / "silk.glsl").read_text(encoding="utf-8")
        for style in drapes.CULTURAL_DRAPES:
            self.assertIn(f'value="{style}"', html)
        for fid in fabrics.FABRIC_PRESETS:
            self.assertIn(f'value="{fid}"', html)
        self.assertIn("fabricSheen", glsl)


if __name__ == "__main__":
    unittest.main()
