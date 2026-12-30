"""Phase 17 tests: Ollama E: config, Qwen 2.5 7B recommendation, 12 fabric presets, and Unified Comparison UI."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import fabrics, llm_assistant, store
from studio.app import app


class Phase17Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_ollama_e_drive_storage_and_qwen_recommendation(self):
        r = self.client.get("/api/assistant/status")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["ollama_models_dir"].lower().startswith("e:"))
        self.assertGreater(body["e_drive_free_gb"], 10.0)
        rec = body["recommended_model"]
        self.assertEqual(rec["id"], "qwen2.5:7b-instruct-q4_K_M")
        self.assertEqual(rec["license"], "Apache-2.0")
        self.assertIsInstance(rec["downloaded"], bool)
        self.assertGreaterEqual(len(llm_assistant.MCP_TOOL_SCHEMAS), 2)

    def test_12_fabric_presets_and_unified_comparison_ui(self):
        all_fabrics = fabrics.list_fabrics()
        self.assertEqual(len(all_fabrics), 12)
        roughnesses = {f["id"]: f["roughness"] for f in all_fabrics}
        self.assertGreater(len(set(roughnesses.values())), 6)

        vton_st = self.client.get("/api/vton/status").json()
        fashn = next(p for p in vton_st["providers"] if p["id"] == "fashn_vton_1_5")
        self.assertFalse(fashn["commercial_permitted"])

        ui_js = (store.ROOT / "frontend" / "build" / "ui.js").read_text(encoding="utf-8")
        self.assertIn("Unified Visual Comparison", ui_js)
        self.assertIn("Sync Zoom:", ui_js)


if __name__ == "__main__":
    unittest.main()
