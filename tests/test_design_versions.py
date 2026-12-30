"""Immutable version history, branching, restore and comparison tests."""

import base64
import hashlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from studio import accounts, store
from studio.app import app
from studio.design import db, versions as v


class DesignVersions(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        data = Path(self.tmp.name) / "data"
        self.enterContext(patch.object(store, "DATA", data))
        self.enterContext(patch.dict(os.environ, {
            "DHAAGA_PUBLIC": "", "DHAAGA_DESIGN_DB": "", "DHAAGA_OWNER": "",
            "DHAAGA_DESIGN_MAX_BYTES": "", "DHAAGA_DESIGN_MAX_VERSIONS": "",
            "DHAAGA_RATE_PER_MIN": "100", "DHAAGA_ALLOWED_HOSTS": "",
        }, clear=False))
        accounts.RATES.clear()
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.raw = (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes()

    def upload(self):
        r = self.client.post(
            "/api/photos", files={"photo": ("Crimson.jpg", self.raw, "image/jpeg")}
        )
        self.assertEqual(r.status_code, 200, r.text[:200])
        d = r.json()
        self.url = "/api/photos/" + d["id"]
        self.origin = store.directory(d["id"])
        self.original_bytes = (self.origin / ("original." + d["ext"])).read_bytes()
        self.manifest_bytes = (self.origin / "manifest.json").read_bytes()
        self.crop_bytes = {
            p.name: p.read_bytes() for p in self.origin.glob("*.png")
        }
        return d

    def project(self, d):
        r = self.client.post("/api/design/projects", json={"origin_photo_id": d["id"]})
        self.assertEqual(r.status_code, 201, r.text[:200])
        return r.json()

    def edited(self, box=(200, 200, 280, 280), colour=(24, 96, 188)):
        im = Image.open(io.BytesIO(self.original_bytes)).convert("RGB")
        ImageDraw.Draw(im).rectangle(box, fill=colour)
        out = io.BytesIO()
        im.save(out, "JPEG", quality=92)
        return out.getvalue()

    def assert_origin_unchanged(self):
        self.assertEqual(
            (self.origin / ("original." + self.doc["ext"])).read_bytes(),
            self.original_bytes,
        )
        self.assertEqual((self.origin / "manifest.json").read_bytes(), self.manifest_bytes)
        self.assertEqual(
            {p.name: p.read_bytes() for p in self.origin.glob("*.png")},
            self.crop_bytes,
        )

    def test_v1_is_byte_identical_copy_and_origin_untouched(self):
        self.doc = self.upload()
        created = self.project(self.doc)
        project, v1 = created["project"], created["version"]
        self.assertEqual(project["mode"], "creative")
        self.assertEqual(project["origin_photo_id"], self.doc["id"])
        self.assertEqual(v1["label"], "V1 — Original saree")
        self.assertEqual(v1["ai_model"], "offline-copy")
        self.assertEqual(v1["depth"], 0)
        self.assertEqual(v1["image_hash"], hashlib.sha256(self.original_bytes).hexdigest())
        r = self.client.get(v1["image_url"])
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.content, self.original_bytes)
        self.assert_origin_unchanged()
        status = self.client.get("/api/status").json()
        self.assertEqual(status["design"]["mode_default"], "original")
        self.assertEqual(status["design"]["projects"], 1)
        self.assertEqual(status["design"]["versions"], 1)
        listing = self.client.get("/api/design/projects").json()["projects"]
        self.assertEqual(len(listing), 1)
        self.assertEqual(self.client.get("/api/design/projects/" + project["id"]).json()["versions"][0]["id"], v1["id"])

    def test_append_only_restore_duplicate_branch_and_metadata(self):
        self.doc = self.upload()
        created = self.project(self.doc)
        pid, v1 = created["project"]["id"], created["version"]["id"]
        image = self.edited()
        r = self.client.post("/api/design/projects/" + pid + "/versions", json={
            "parent_version_id": v1, "label": "V2 — Blue patch",
            "image_base64": base64.b64encode(image).decode("ascii"),
            "user_prompt": "Change only the border to golden colour",
            "selected_region": {"component": "border", "box": [200, 200, 80, 80]},
            "editing_params": {"feather": 4},
        })
        self.assertEqual(r.status_code, 201, r.text[:200])
        v2 = r.json()
        self.assertEqual(v2["depth"], 1)
        self.assertEqual(v2["parent_version_id"], v1)
        self.assertEqual(v2["image_hash"], hashlib.sha256(image).hexdigest())
        self.assertEqual(v2["selected_region"]["component"], "border")

        restored = self.client.post("/api/design/versions/" + v1 + "/restore").json()
        dup = self.client.post("/api/design/versions/" + v2["id"] + "/duplicate").json()
        branch = self.client.post("/api/design/versions/" + restored["id"] + "/branch").json()
        self.assertEqual(restored["parent_version_id"], v1)
        self.assertEqual(restored["image_hash"], created["version"]["image_hash"])
        self.assertEqual(dup["parent_version_id"], v2["id"])
        self.assertEqual(branch["parent_version_id"], restored["id"])
        self.assertNotEqual(branch["branch_id"], restored["branch_id"])
        self.assertEqual(branch["root_version_id"], restored["id"])
        self.assertEqual(self.client.get(branch["image_url"]).content, self.original_bytes)
        self.assert_origin_unchanged()

        all_versions = self.client.get("/api/design/projects/" + pid).json()["versions"]
        self.assertEqual(len(all_versions), 5)
        edges = self.client.get("/api/design/projects/" + pid).json()["edges"]
        self.assertEqual(len(edges), 4)

        patch = self.client.patch("/api/design/versions/" + v2["id"], json={
            "label": "Golden border", "favourite": True, "approval_status": "approved",
        })
        self.assertEqual(patch.status_code, 200)
        self.assertEqual(patch.json()["label"], "Golden border")
        self.assertTrue(patch.json()["favourite"])
        self.assertEqual(patch.json()["approval_status"], "approved")

        self.assertEqual(self.client.request("DELETE", "/api/design/versions/" + v2["id"]).status_code, 400)
        self.assertEqual(
            self.client.request("DELETE", "/api/design/versions/" + v2["id"], json={"confirm": True}).status_code,
            400,
        )
        self.assertEqual(
            self.client.request("DELETE", "/api/design/versions/" + v1, json={"confirm": True}).status_code,
            400,
        )
        self.assertEqual(
            self.client.request("DELETE", "/api/design/versions/" + dup["id"], json={"confirm": True}).status_code,
            200,
        )
        self.assertEqual(len(self.client.get("/api/design/projects/" + pid).json()["versions"]), 4)
        self.assert_origin_unchanged()

    def test_multipart_upload_mask_and_validation(self):
        self.doc = self.upload()
        created = self.project(self.doc)
        pid, v1 = created["project"]["id"], created["version"]["id"]
        im = Image.open(io.BytesIO(self.original_bytes)).convert("RGB")
        mask = Image.new("L", im.size, 0)
        ImageDraw.Draw(mask).rectangle((200, 200, 280, 280), fill=255)
        mb = io.BytesIO()
        mask.save(mb, "PNG")
        r = self.client.post(
            "/api/design/projects/" + pid + "/versions/upload",
            data={
                "parent_version_id": v1, "label": "V2 — Uploaded edit",
                "selected_region": json.dumps({"component": "pallu"}),
            },
            files={
                "image": ("edit.jpg", self.edited(), "image/jpeg"),
                "mask": ("mask.png", mb.getvalue(), "image/png"),
            },
        )
        self.assertEqual(r.status_code, 201, r.text[:200])
        v2 = r.json()
        self.assertTrue(v2["mask_url"])
        mr = self.client.get(v2["mask_url"])
        self.assertEqual(mr.status_code, 200)
        self.assertEqual(mr.headers["content-type"], "image/png")
        self.assertEqual(Image.open(io.BytesIO(mr.content)).size, im.size)
        self.assertEqual(
            db.database().execute("SELECT COUNT(*) FROM selection_masks").fetchone()[0], 1
        )
        bad = Image.new("L", (10, 10), 255)
        bb = io.BytesIO()
        bad.save(bb, "PNG")
        r = self.client.post(
            "/api/design/projects/" + pid + "/versions/upload",
            data={"parent_version_id": v2["id"], "label": "Bad mask"},
            files={
                "image": ("edit.jpg", self.edited(), "image/jpeg"),
                "mask": ("mask.png", bb.getvalue(), "image/png"),
            },
        )
        self.assertEqual(r.status_code, 400)
        self.assert_origin_unchanged()

    def test_compare_is_deterministic_pixel_diff(self):
        self.doc = self.upload()
        created = self.project(self.doc)
        pid, v1 = created["project"]["id"], created["version"]["id"]
        same = self.client.get(f"/api/design/projects/{pid}/compare?left={v1}&right={v1}").json()
        self.assertTrue(same["diff"]["sha_equal"])
        self.assertEqual(same["diff"]["changed_pixels"], 0)
        self.assertEqual(same["diff"]["mean_absolute_difference"], 0)
        v2 = self.client.post("/api/design/projects/" + pid + "/versions", json={
            "parent_version_id": v1, "label": "Blue patch",
            "image_base64": base64.b64encode(self.edited()).decode("ascii"),
        }).json()
        diff = self.client.get(f"/api/design/projects/{pid}/compare?left={v1}&right={v2['id']}").json()
        self.assertFalse(diff["diff"]["sha_equal"])
        self.assertGreater(diff["diff"]["changed_pixels"], 0)
        self.assertGreater(diff["diff"]["mean_absolute_difference"], 0)
        self.assertEqual(diff["diff"]["width"], self.doc["width"])
        self.assertEqual(diff["diff"]["height"], self.doc["height"])
        self.assert_origin_unchanged()

    def test_invalid_input_and_delete_confirmation(self):
        self.doc = self.upload()
        created = self.project(self.doc)
        pid, v1 = created["project"]["id"], created["version"]["id"]
        self.assertEqual(
            self.client.post("/api/design/projects/" + pid + "/versions", json={
                "parent_version_id": v1, "label": "Bad base64", "image_base64": "!!!",
            }).status_code,
            400,
        )
        self.assertEqual(
            self.client.post("/api/design/projects/" + pid + "/versions", json={
                "parent_version_id": v1, "label": "Missing source",
            }).status_code,
            422,
        )
        small = io.BytesIO()
        Image.new("RGB", (32, 32), "red").save(small, "PNG")
        self.assertEqual(
            self.client.post("/api/design/projects/" + pid + "/versions", json={
                "parent_version_id": v1, "label": "Wrong size",
                "image_base64": base64.b64encode(small.getvalue()).decode("ascii"),
            }).status_code,
            400,
        )
        self.assertEqual(self.client.request("DELETE", "/api/design/projects/" + pid).status_code, 400)
        self.assertEqual(
            self.client.request("DELETE", "/api/design/projects/" + pid, json={"confirm": True}).status_code,
            200,
        )
        self.assertFalse((v.design_root() / pid).exists())
        self.assert_origin_unchanged()

    def test_storage_and_version_limits(self):
        self.doc = self.upload()
        self.enterContext(patch.dict(os.environ, {"DHAAGA_DESIGN_MAX_BYTES": str(900 * 1024)}))
        created = self.project(self.doc)
        pid, v1 = created["project"]["id"], created["version"]["id"]
        r = self.client.post("/api/design/projects/" + pid + "/versions", json={
            "parent_version_id": v1, "label": "Too large",
            "image_base64": base64.b64encode(self.edited()).decode("ascii"),
        })
        self.assertEqual(r.status_code, 429)
        self.enterContext(patch.dict(os.environ, {
            "DHAAGA_DESIGN_MAX_BYTES": "", "DHAAGA_DESIGN_MAX_VERSIONS": "2",
        }))
        parent = v1
        for label in ("V2", "V3"):
            r = self.client.post("/api/design/projects/" + pid + "/versions", json={
                "parent_version_id": parent, "label": label,
                "image_base64": base64.b64encode(self.edited()).decode("ascii"),
            })
            self.assertEqual(r.status_code, 201 if label == "V2" else 429, r.text[:200])
            if r.status_code == 201:
                parent = r.json()["id"]
        self.assert_origin_unchanged()

    def test_public_mode_owner_isolation(self):
        self.enterContext(patch.dict(os.environ, {
            "DHAAGA_PUBLIC": "1", "DHAAGA_ALLOWED_HOSTS": "testserver",
            "DHAAGA_RATE_PER_MIN": "100",
        }))
        accounts.RATES.clear()
        self.assertEqual(
            self.client.post("/api/auth/register", json={"username": "designer_a", "password": "password-one"}).status_code,
            200,
        )
        d = self.client.post("/api/sample/flat").json()
        created = self.project(d)
        pid, v1 = created["project"]["id"], created["version"]
        self.assertEqual(self.client.get("/api/design/projects").json()["projects"][0]["id"], pid)
        self.client.post("/api/auth/logout")
        self.assertEqual(self.client.get("/api/design/projects").status_code, 401)
        self.assertEqual(
            self.client.post("/api/auth/register", json={"username": "designer_b", "password": "password-two"}).status_code,
            200,
        )
        self.assertEqual(self.client.get("/api/design/projects").json()["projects"], [])
        self.assertEqual(self.client.get("/api/design/projects/" + pid).status_code, 404)
        self.assertEqual(self.client.get("/api/design/versions/" + v1["id"]).status_code, 404)
        self.assertEqual(self.client.get(v1["image_url"]).status_code, 404)
        self.assertEqual(
            self.client.post("/api/design/projects", json={"origin_photo_id": d["id"]}).status_code,
            404,
        )
        self.assertEqual(
            self.client.post("/api/design/projects/" + pid + "/versions", json={
                "parent_version_id": v1["id"], "label": "Intruder",
                "image_base64": base64.b64encode(self.raw).decode("ascii"),
            }).status_code,
            404,
        )

    def test_status_reports_cpu_gpu_without_fabricated_metrics(self):
        self.doc = self.upload()
        status = self.client.get("/api/status").json()
        self.assertIsInstance(status["cuda"]["available"], bool)
        self.assertEqual(status["design"]["mode_default"], "original")
        self.assertGreater(status["design"]["max_bytes"], 0)
        for key in ("accuracy", "iou", "dice", "progress_percent"):
            self.assertNotIn(key, json.dumps(status["design"]))
        self.assertEqual(self.client.post(self.url + "/assistant", json={"text": "Show in 3D"}).status_code, 200)
        self.assert_origin_unchanged()


if __name__ == "__main__":
    unittest.main()
