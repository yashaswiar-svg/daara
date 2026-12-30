"""Phase 10.27 & 10.28 tests: 30-variety Saree Knowledge Library, HD presets, and VTON job queue."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import store
from studio.app import app


class Phase1027And1028Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_saree_knowledge_library_has_30_varieties_and_filters(self):
        r = self.client.get("/api/sarees/library")
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["total"], 30)
        self.assertEqual(body["count"], 30)
        self.assertIn("cannot authenticate", body["authenticity_note"].lower())

        q = self.client.get("/api/sarees/library", params={"q": "kanjivaram"})
        self.assertEqual(q.status_code, 200)
        self.assertGreaterEqual(q.json()["count"], 1)

        item = self.client.get("/api/sarees/library/kanjivaram")
        self.assertEqual(item.status_code, 200)
        self.assertEqual(item.json()["name"], "Kanjivaram Silk")

        missing = self.client.get("/api/sarees/library/unknown_weave")
        self.assertEqual(missing.status_code, 404)

    def test_vton_job_queue_dedup_cancel_retry_and_hd_presets(self):
        st = self.client.get("/api/vton/status")
        self.assertEqual(st.status_code, 200)
        presets = st.json()["output_presets"]
        self.assertEqual(presets["standard"], [576, 768])
        self.assertEqual(presets["high"], [768, 1024])
        self.assertEqual(presets["hd"], [1080, 1440])

        s = self.client.post("/api/sample/flat")
        self.assertEqual(s.status_code, 200)
        uid = s.json()["id"]

        j1 = self.client.post("/api/vton/jobs", json={"uid": uid, "quality": "hd"})
        self.assertEqual(j1.status_code, 200)
        job_id = j1.json()["job_id"]
        self.assertTrue(j1.json()["upscaled"])

        j2 = self.client.post("/api/vton/jobs", json={"uid": uid, "quality": "hd"})
        self.assertEqual(j2.status_code, 200)
        self.assertTrue(j2.json().get("deduplicated"))
        self.assertEqual(j2.json()["job_id"], job_id)

        c = self.client.post(f"/api/vton/jobs/{job_id}/cancel")
        self.assertEqual(c.status_code, 200)
        self.assertEqual(c.json()["status"], "cancelled")

        rt = self.client.post(f"/api/vton/jobs/{job_id}/retry")
        self.assertEqual(rt.status_code, 200)
        self.assertEqual(rt.json()["status"], "queued")

        lst = self.client.get("/api/vton/jobs", params={"uid": uid})
        self.assertEqual(lst.status_code, 200)
        self.assertEqual(len(lst.json()["jobs"]), 1)


if __name__ == "__main__":
    unittest.main()
