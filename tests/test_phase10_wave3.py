"""Phase 10 Wave 3 tests: realistic skin/eye shaders, personalised avatar profile, presentation controls."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import avatar, store
from studio.app import app


class Phase10Wave3Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_avatar_face_analysis_and_profile_lifecycle(self):
        portrait = (store.ROOT / "samples" / "Portrait.png").read_bytes()
        r = self.client.post(
            "/api/avatar/analyse-face",
            files={"photo": ("Portrait.png", portrait, "image/png")},
        )
        self.assertEqual(r.status_code, 200, r.text)
        data = r.json()
        self.assertTrue(data["local_only"])
        self.assertIn(data["tone_index"], range(5))
        self.assertEqual(len(data["face_box"]), 4)

        put = self.client.put(
            "/api/avatar/profile",
            json={"height": 170, "bust": 94, "tone": data["tone_index"], "hairstyle": "braid"},
        )
        self.assertEqual(put.status_code, 200)
        self.assertEqual(put.json()["height"], 170)
        self.assertEqual(put.json()["hairstyle"], "braid")

        got = self.client.get("/api/avatar/profile")
        self.assertEqual(got.status_code, 200)
        self.assertEqual(got.json()["bust"], 94)

        deleted = self.client.delete("/api/avatar/profile")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(deleted.json()["height"], 165)

    def test_stage_has_sss_skin_and_camera_presets(self):
        stage = Path(__file__).resolve().parents[1] / "frontend" / "public" / "stage"
        glsl = (stage / "silk.glsl").read_text(encoding="utf-8")
        html = (stage / "index.html").read_text(encoding="utf-8")
        self.assertIn("scatter", glsl)
        self.assertIn("cornea", glsl)
        for btn_id in ("viewFront", "viewSide", "viewBack", "snapshot"):
            self.assertIn(f'id="{btn_id}"', html)


if __name__ == "__main__":
    unittest.main()
