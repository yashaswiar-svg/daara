"""Phase 10 Wave 5 tests: viewing modes, VTON consent gate, and accuracy-check endpoint."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import store, vton
from studio.app import app


class Phase10Wave5Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_vton_status_and_consent_gate(self):
        st = self.client.get("/api/vton/status")
        self.assertEqual(st.status_code, 200)
        body = st.json()
        self.assertEqual(len(body["modes"]), 4)
        self.assertTrue(body["consent_required"])
        self.assertIsInstance(body["configured"], bool)

        r = self.client.post("/api/sample/flat")
        self.assertEqual(r.status_code, 200)
        uid = r.json()["id"]

        denied = self.client.post(f"/api/photos/{uid}/vton", json={"consent": False})
        self.assertEqual(denied.status_code, 403)

        not_impl = self.client.post(
            f"/api/photos/{uid}/vton", json={"consent": True, "provider": "catvton"}
        )
        self.assertEqual(not_impl.status_code, 501)

    def test_accuracy_check_endpoint_and_ui_bundle(self):
        r = self.client.post("/api/sample/flat")
        self.assertEqual(r.status_code, 200)
        uid = r.json()["id"]

        acc = self.client.get(f"/api/photos/{uid}/accuracy-check")
        self.assertEqual(acc.status_code, 200, acc.text)
        data = acc.json()
        self.assertIn("mean_delta_e_00", data["colour_check"])
        self.assertEqual(len(data["viewing_modes"]), 4)
        self.assertIn("CIEDE2000", data["honest_note"])

        ui_js = (store.ROOT / "frontend" / "build" / "ui.js").read_text(encoding="utf-8")
        self.assertIn("Check Product Accuracy", ui_js)


if __name__ == "__main__":
    unittest.main()
