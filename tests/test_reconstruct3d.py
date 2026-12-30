"""End-to-end tests for fal.ai FASHN v1.6 → Tripo H3.1 / Hunyuan3D GLB workflow."""

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from PIL import Image

from studio import reconstruct3d, store, tailor
from studio.app import app


def _png_bytes(color=(180, 30, 40)):
    buf = io.BytesIO()
    Image.new("RGB", (64, 96), color).save(buf, "PNG")
    return buf.getvalue()


def _fake_resp(status_code=200, json_data=None, content=b""):
    r = MagicMock()
    r.status_code = status_code
    r.content = content
    r.json.return_value = json_data if json_data is not None else {}
    return r


class Reconstruct3DTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)
        self.enterContext(patch.object(store, "DATA", self.tmp_path))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_honest_refusal_without_key_or_consent(self):
        with patch.object(reconstruct3d, "_read_dotenv_value", return_value=""):
            st = self.client.get("/api/3d/pipeline").json()
            self.assertFalse(st["cloud_ready"])
            self.assertFalse(st["paid_api_enabled"])
            self.assertFalse(st["auto_retry"])
            uid = self.client.post("/api/sample/flat").json()["id"]
            self.assertEqual(
                self.client.post(f"/api/photos/{uid}/reconstruct3d", json={"consent": False}).status_code,
                403,
            )
            self.assertEqual(
                self.client.post(f"/api/photos/{uid}/reconstruct3d", json={"consent": True}).status_code,
                501,
            )

    def test_paid_api_blocked_unless_explicitly_opted_in(self):
        uid = self.client.post("/api/sample/flat").json()["id"]
        with patch.dict(os.environ, {"FAL_KEY": "present-but-disabled", "DHAAGA_ENABLE_PAID_API": "0"}, clear=False):
            st = self.client.get("/api/3d/pipeline").json()
            self.assertFalse(st["paid_api_enabled"])
            self.assertFalse(st["cloud_ready"])
            r = self.client.post(
                f"/api/photos/{uid}/reconstruct3d",
                json={"consent": True, "provider": "fal"},
            )
            self.assertEqual(r.status_code, 403)
            self.assertIn("opt-in", r.text.lower())

    def test_full_fal_queue_pipeline_fashn_v16_to_tripo_h31_glb(self):
        uid = self.client.post("/api/sample/flat").json()["id"]
        tryon_png = _png_bytes((200, 120, 60))
        sample_glb = (tailor.STAGE / "Dhaaga.glb").read_bytes()

        calls = {"post": [], "get": []}
        status_polls = {"fashn": 0, "tripo": 0}

        def fake_post(url, json=None, headers=None, **kwargs):
            calls["post"].append((url, json, headers))
            if "fashn/tryon/v1.6" in url:
                return _fake_resp(
                    202,
                    {
                        "status": "IN_QUEUE",
                        "status_url": "https://queue.fal.run/fashn/status/1",
                        "response_url": "https://queue.fal.run/fashn/resp/1",
                    },
                )
            if "tripo3d/h3.1/image-to-3d" in url:
                return _fake_resp(
                    202,
                    {
                        "status": "IN_QUEUE",
                        "status_url": "https://queue.fal.run/tripo/status/2",
                        "response_url": "https://queue.fal.run/tripo/resp/2",
                    },
                )
            raise AssertionError(f"Unexpected POST url: {url}")

        def fake_get(url, headers=None, **kwargs):
            calls["get"].append((url, headers))
            if url == "https://queue.fal.run/fashn/status/1":
                status_polls["fashn"] += 1
                state = "IN_PROGRESS" if status_polls["fashn"] == 1 else "COMPLETED"
                return _fake_resp(200, {"status": state})
            if url == "https://queue.fal.run/fashn/resp/1":
                return _fake_resp(200, {"images": [{"url": "https://cdn.fal.test/tryon.png"}]})
            if url == "https://cdn.fal.test/tryon.png":
                return _fake_resp(200, content=tryon_png)
            if url == "https://queue.fal.run/tripo/status/2":
                status_polls["tripo"] += 1
                return _fake_resp(200, {"status": "COMPLETED"})
            if url == "https://queue.fal.run/tripo/resp/2":
                return _fake_resp(
                    200,
                    {
                        "model_urls": {
                            "pbr_model": {"url": "https://cdn.fal.test/model.glb"},
                            "glb": {"url": "https://cdn.fal.test/base.glb"},
                        }
                    },
                )
            if url == "https://cdn.fal.test/model.glb":
                return _fake_resp(200, content=sample_glb)
            raise AssertionError(f"Unexpected GET url: {url}")

        fake_client = MagicMock()
        fake_client.__enter__.return_value = fake_client
        fake_client.__exit__.return_value = None
        fake_client.post.side_effect = fake_post
        fake_client.get.side_effect = fake_get

        with (
            patch.dict(os.environ, {"FAL_KEY": "test-key-never-logged", "DHAAGA_ENABLE_PAID_API": "1"}),
            patch.object(reconstruct3d.httpx, "Client", return_value=fake_client),
            patch.object(reconstruct3d.time, "sleep", return_value=None),
        ):
            r = self.client.post(
                f"/api/photos/{uid}/reconstruct3d",
                json={
                    "consent": True,
                    "provider": "fal",
                    "mesh_model": "tripo_h3_1",
                    "texture_quality": "hd",
                    "garment_photo_type": "flat-lay",
                    "store_io": False,
                },
            )
            self.assertEqual(r.status_code, 200, r.text)
            meta = r.json()
            self.assertEqual(meta["est_cost_usd"], 0.475)
            self.assertFalse(meta["store_io"])
            self.assertTrue(meta["has_tryon_image"])
            self.assertEqual(meta["tryon_endpoint"], "fal-ai/fashn/tryon/v1.6")
            self.assertEqual(meta["mesh_endpoint"], "tripo3d/h3.1/image-to-3d")

        # Verify privacy header & payloads sent to fal.ai
        self.assertEqual(len(calls["post"]), 2)
        fashn_url, fashn_body, fashn_hdrs = calls["post"][0]
        self.assertTrue(fashn_url.endswith("/fal-ai/fashn/tryon/v1.6"))
        self.assertEqual(fashn_hdrs["X-Fal-Store-IO"], "0")
        self.assertEqual(fashn_hdrs["Authorization"], "Key test-key-never-logged")
        self.assertEqual(fashn_body["category"], "one-pieces")
        self.assertEqual(fashn_body["mode"], "quality")
        self.assertEqual(fashn_body["garment_photo_type"], "flat-lay")
        self.assertTrue(fashn_body["model_image"].startswith("data:image/"))
        self.assertTrue(fashn_body["garment_image"].startswith("data:image/"))

        tripo_url, tripo_body, tripo_hdrs = calls["post"][1]
        self.assertTrue(tripo_url.endswith("/tripo3d/h3.1/image-to-3d"))
        self.assertEqual(tripo_hdrs["X-Fal-Store-IO"], "0")
        self.assertEqual(tripo_body["image_url"], "https://cdn.fal.test/tryon.png")
        self.assertEqual(tripo_body["texture"], "HD")

        # Verify generated try-on PNG & 3D GLB are served cleanly to the viewer
        t_res = self.client.get(f"/api/photos/{uid}/reconstruct3d/tryon")
        self.assertEqual(t_res.status_code, 200)
        self.assertEqual(t_res.content, tryon_png)
        g_res = self.client.get(f"/api/photos/{uid}/model/custom")
        self.assertEqual(g_res.status_code, 200)
        self.assertEqual(g_res.content[:4], b"glTF")

        # Verify delete cleans up GLB, meta, and try-on preview
        self.assertEqual(self.client.delete(f"/api/photos/{uid}/model/custom").status_code, 200)
        self.assertEqual(self.client.get(f"/api/photos/{uid}/reconstruct3d/tryon").status_code, 404)
        self.assertEqual(self.client.get(f"/api/photos/{uid}/model/custom").status_code, 404)


if __name__ == "__main__":
    unittest.main()
