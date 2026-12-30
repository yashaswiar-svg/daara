"""Phase 10.20 tests: FASHN VTON v1.5 registry, consent gate, and output image route."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import store, vton
from studio.app import app


class Phase1020Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_fashn_status_and_non_commercial_classification(self):
        st = self.client.get("/api/vton/status")
        self.assertEqual(st.status_code, 200)
        by_id = {p["id"]: p for p in st.json()["providers"]}
        self.assertIn("fashn_vton_1_5", by_id)
        self.assertFalse(by_id["fashn_vton_1_5"]["commercial_permitted"])
        self.assertIn("NSCL", by_id["fashn_vton_1_5"]["license"])

    def test_vton_consent_and_image_route_validation(self):
        r = self.client.post("/api/sample/flat")
        self.assertEqual(r.status_code, 200)
        uid = r.json()["id"]

        denied = self.client.post(f"/api/photos/{uid}/vton", json={"consent": False})
        self.assertEqual(denied.status_code, 403)

        bad_file = self.client.get(f"/api/photos/{uid}/vton/not_vton.png")
        self.assertEqual(bad_file.status_code, 400)

        missing = self.client.get(f"/api/photos/{uid}/vton/vton_missing.png")
        self.assertEqual(missing.status_code, 404)

        ui_js = (store.ROOT / "frontend" / "build" / "ui.js").read_text(encoding="utf-8")
        self.assertIn("AI Try-On (C/D)", ui_js)
        self.assertIn("Mode D", ui_js)


if __name__ == "__main__":
    unittest.main()
