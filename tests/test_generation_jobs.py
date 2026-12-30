"""Provider registry, generation queue and offline generative preset tests."""

import base64
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from studio import accounts, segmentation, store
from studio.app import app
from studio.design import db, jobs, masks, versions


class GenerationJobs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        data = Path(self.tmp.name) / "data"
        self.enterContext(patch.object(store, "DATA", data))
        self.enterContext(patch.object(segmentation, "person_mask", lambda im: None))
        self.enterContext(patch.dict(os.environ, {
            "DHAAGA_PUBLIC": "", "DHAAGA_DESIGN_DB": "", "DHAAGA_OWNER": "",
            "DHAAGA_DESIGN_MAX_BYTES": "", "DHAAGA_DESIGN_MAX_VERSIONS": "",
            "DHAAGA_JOBS_INLINE": "1", "DHAAGA_ENABLE_EXTERNAL_AI": "",
            "DHAAGA_RATE_PER_MIN": "100", "DHAAGA_ALLOWED_HOSTS": "",
        }, clear=False))
        accounts.RATES.clear()
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.raw = (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes()

    def upload(self):
        r = self.client.post("/api/photos", files={"photo": ("Crimson.jpg", self.raw, "image/jpeg")})
        self.assertEqual(r.status_code, 200, r.text[:200])
        return r.json()

    def setup_project(self):
        doc = self.upload()
        r = self.client.post("/api/design/projects", json={"origin_photo_id": doc["id"]})
        self.assertEqual(r.status_code, 201, r.text[:200])
        created = r.json()
        pid, vid = created["project"]["id"], created["version"]["id"]
        sel = self.client.post(
            f"/api/design/projects/{pid}/selection",
            json={"version_id": vid, "tool": "rectangle", "geometry": {"box": [200, 200, 300, 300]}},
        )
        self.assertEqual(sel.status_code, 200, sel.text[:200])
        with Image.open(io.BytesIO(self.raw)) as src:
            self.base = np.asarray(src.convert("RGB"), dtype=np.uint8)
        return pid, vid

    def test_provider_catalog_is_offline_first(self):
        r = self.client.get("/api/design/providers")
        self.assertEqual(r.status_code, 200, r.text[:200])
        data = r.json()
        self.assertFalse(data["external_enabled"])
        self.assertEqual(data["active_model"], "offline-generative")
        self.assertEqual(len(data["presets"]), 5)
        by_id = {m["id"]: m for m in data["models"]}
        self.assertEqual(by_id["offline-generative"]["status"], "available")
        self.assertEqual(by_id["openai-images"]["status"], "disabled")
        self.assertFalse(by_id["yolov8n-seg-coco"]["requires_download"])

    def test_every_preset_produces_version_with_exact_outside_mask(self):
        pid, vid = self.setup_project()
        for preset in ("zari-highlight", "pallu-repeat", "motif-scatter", "fabric-reweave", "palette-transfer"):
            with self.subTest(preset=preset):
                r = self.client.post(
                    "/api/design/jobs",
                    json={
                        "project_id": pid,
                        "parent_version_id": vid,
                        "model_id": "offline-generative",
                        "preset": preset,
                        "params": {"strength": 0.6, "seed": 7},
                    },
                )
                self.assertEqual(r.status_code, 201, r.text[:200])
                job = r.json()
                self.assertEqual(job["status"], "succeeded", job)
                self.assertEqual(job["progress"], 1.0)
                new_vid = job["version_id"]
                self.assertTrue(new_vid)
                detail = self.client.get("/api/design/versions/" + new_vid).json()
                self.assertEqual(detail["ai_model"], "offline-generative")
                image = self.client.get("/api/design/versions/" + new_vid + "/image")
                self.assertEqual(image.status_code, 200)
                with Image.open(io.BytesIO(image.content)) as src:
                    out = np.asarray(src.convert("RGB"), dtype=np.uint8)
                self.assertEqual(out.shape, self.base.shape)
                raw_mask = self.client.get(
                    f"/api/design/projects/{pid}/selection/mask?version_id={vid}"
                ).content
                mask = masks.from_png(raw_mask, (self.base.shape[1], self.base.shape[0])).astype(bool)
                self.assertTrue(np.array_equal(out[~mask], self.base[~mask]))
                self.assertTrue(np.any(out[200:500, 200:500] != self.base[200:500, 200:500]))
                vid = new_vid

    def test_cancel_queued_job_and_reject_external_model(self):
        pid, vid = self.setup_project()
        r = self.client.post(
            "/api/design/jobs",
            json={"project_id": pid, "parent_version_id": vid, "model_id": "openai-images", "preset": "zari-highlight"},
        )
        self.assertEqual(r.status_code, 400, r.text[:200])
        with db.connect() as conn:
            jid = "a" * 32
            stamp = db.now()
            conn.execute(
                "INSERT INTO generation_jobs "
                "(id, project_id, parent_version_id, owner_id, model_id, preset, params_json, "
                "status, progress, created, updated) VALUES (?, ?, ?, ?, ?, ?, '{}', 'queued', 0, ?, ?)",
                (jid, pid, vid, versions.owner_id(), "offline-generative", "zari-highlight", stamp, stamp),
            )
        c = self.client.post("/api/design/jobs/" + jid + "/cancel")
        self.assertEqual(c.status_code, 200, c.text[:200])
        self.assertEqual(self.client.get("/api/design/jobs/" + jid).json()["status"], "queued")
        with db.connect() as conn:
            self.assertEqual(conn.execute("SELECT cancel FROM generation_jobs WHERE id = ?", (jid,)).fetchone()[0], 1)
            conn.execute("UPDATE generation_jobs SET status = 'cancelled' WHERE id = ?", (jid,))


if __name__ == "__main__":
    unittest.main()
