"""Phase 16 tests: AI Model Manager, safe switching, GPU mutex, and API-key-free dataset importer."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from studio import llm_assistant, store
from studio.app import app
from tools import import_local_dataset


class Phase16Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)
        self.enterContext(patch.object(store, "DATA", self.tmp_path))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_model_manager_status_and_safe_switching(self):
        r = self.client.get("/api/models/manager")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertIn("hardware", body)
        self.assertIn("active", body)
        self.assertIn("fallbacks", body)
        by_id = {m["id"]: m for m in body["models"]}
        self.assertFalse(by_id["fashn_vton_1_5"]["commercial_eligible"])
        self.assertTrue(by_id["opencv_grabcut"]["commercial_eligible"])

        # Unavailable model cannot be activated or downloaded automatically
        bad = self.client.post(
            "/api/models/manager/active",
            json={"capability": "assistant", "model_id": "api"},
        )
        self.assertEqual(bad.status_code, 422)

        ok = self.client.post(
            "/api/models/manager/active",
            json={"capability": "assistant", "model_id": "offline"},
        )
        self.assertEqual(ok.status_code, 200)

        ui_js = (store.ROOT / "frontend" / "build" / "ui.js").read_text(encoding="utf-8")
        self.assertIn("AI Model Manager", ui_js)

    def test_local_dataset_importer_deduplicates_without_api_key(self):
        src = self.tmp_path / "src_imgs"
        dest = self.tmp_path / "saree_real"
        src.mkdir()
        im = Image.new("RGB", (64, 64), (160, 20, 30))
        im.save(src / "saree_a.png", "PNG")
        (src / "saree_a.txt").write_text("0 0.5 0.5 0.8 0.8\n", encoding="utf-8")
        im.save(src / "saree_a_dup.png", "PNG")

        res = import_local_dataset.import_local_folder(
            src, split="train", license_name="CC-BY-4.0", source_note="local_test", dest_root=dest
        )
        self.assertEqual(res["imported"], 1)
        self.assertEqual(res["skipped_duplicates"], 1)
        self.assertEqual(res["classes"], 14)
        self.assertTrue((dest / "PROVENANCE.txt").is_file())

    def test_ollama_gpu_unload_helper_is_safe(self):
        unloaded = llm_assistant.unload_ollama_if_running()
        self.assertIsInstance(unloaded, list)


if __name__ == "__main__":
    unittest.main()
