"""Phase 15 tests: configurable assistant providers, 8-turn conversation, and paste fallback."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import store
from studio.app import app


class Phase15Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_assistant_status_and_api_consent_gate(self):
        st = self.client.get("/api/assistant/status")
        self.assertEqual(st.status_code, 200)
        by_id = {p["id"]: p for p in st.json()["providers"]}
        self.assertTrue(by_id["offline"]["available"])
        self.assertTrue(by_id["api"]["requires_consent"])

        uid = self.client.post("/api/sample/flat").json()["id"]
        denied = self.client.post(
            f"/api/photos/{uid}/assistant",
            json={"text": "Show pallu", "provider": "api", "consent": False},
        )
        self.assertEqual(denied.status_code, 403)

    def test_eight_turn_assistant_conversation_and_react_paste_bundle(self):
        uid = self.client.post("/api/sample/flat").json()["id"]
        turns = [
            ("Show me this saree in 3D.", "stage"),
            ("Change the border to dark green.", "recolour"),
            ("Keep the zari gold.", "recolour"),
            ("Make the green slightly darker.", "recolour"),
            ("Show it in Gujarati drape.", "stage"),
            ("Compare it with the original.", "compare"),
            ("Try it on my uploaded photo.", "vton_personal"),
            ("Restore the original design.", "restore_original"),
        ]
        for msg, expected_action in turns:
            res = self.client.post(f"/api/photos/{uid}/assistant", json={"text": msg})
            self.assertEqual(res.status_code, 200, f"Failed on {msg}: {res.text}")
            self.assertEqual(res.json()["action"], expected_action, f"Mismatch on {msg}")

        ui_js = (store.ROOT / "frontend" / "build" / "ui.js").read_text(encoding="utf-8")
        self.assertIn("Upload / Paste (keep link)", ui_js)


if __name__ == "__main__":
    unittest.main()
