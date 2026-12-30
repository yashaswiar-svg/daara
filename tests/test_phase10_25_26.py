"""Phase 10.25 & 10.26 tests: Adult model library, poses, custom uploads, privacy & framing guide."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import models_lib, store
from studio.app import app


class Phase1025And1026Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_models_library_has_six_profiles_and_eight_poses(self):
        r = self.client.get("/api/models")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertGreaterEqual(len(body["profiles"]), 6)
        self.assertGreaterEqual(len(body["poses"]), 8)
        by_id = {p["id"]: p for p in body["profiles"]}
        self.assertTrue(by_id["neutral_synthetic"]["available"])
        self.assertEqual(by_id["neutral_synthetic"]["source_type"], "synthetic")
        # Unavailable profiles are honestly marked unavailable rather than fabricated
        self.assertFalse(by_id["petite_classic"]["available"])
        self.assertTrue(by_id["petite_classic"]["note"])

    def test_custom_model_upload_validation_favourite_and_delete(self):
        portrait = (store.ROOT / "samples" / "Portrait.png").read_bytes()
        bad = self.client.post(
            "/api/models/custom",
            files={"photo": ("portrait.png", portrait, "image/png")},
            data={"name": "FaceOnly"},
        )
        self.assertEqual(bad.status_code, 422)

        full = (store.ROOT / "samples" / "Model_Neutral.png").read_bytes()
        ok = self.client.post(
            "/api/models/custom",
            files={"photo": ("full.png", full, "image/png")},
            data={"name": "Studio Test Model"},
        )
        self.assertEqual(ok.status_code, 200)
        mid = ok.json()["id"]

        fav = self.client.post(f"/api/models/{mid}/favourite")
        self.assertEqual(fav.status_code, 200)
        self.assertIn(mid, fav.json()["favourites"])

        rst = self.client.post("/api/models/reset")
        self.assertEqual(rst.status_code, 200)
        self.assertEqual(rst.json()["default_id"], "neutral_synthetic")

        d = self.client.delete(f"/api/models/custom/{mid}")
        self.assertEqual(d.status_code, 200)
        d2 = self.client.delete(f"/api/models/custom/{mid}")
        self.assertEqual(d2.status_code, 404)

    def test_owner_isolation_and_framing_guide(self):
        full = (store.ROOT / "samples" / "Model_Neutral.png").read_bytes()
        models_lib.upload_custom_model("alice", "Alice Model", full)
        alice_list = models_lib.list_models("alice")
        bob_list = models_lib.list_models("bob")
        self.assertEqual(len(alice_list["custom"]), 1)
        self.assertEqual(len(bob_list["custom"]), 0)

        fg = self.client.get("/api/vton/framing-guide")
        self.assertEqual(fg.status_code, 200)
        self.assertIn("requirements", fg.json())
        self.assertIn("privacy_notice", fg.json())


if __name__ == "__main__":
    unittest.main()
