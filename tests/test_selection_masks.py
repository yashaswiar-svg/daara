"""Selection tools, component heuristics and outside-mask invariance tests."""

import base64
import io
import json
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
from studio.design import db, masks

def fake_person(im):
    arr = np.zeros((im.height, im.width), np.uint8)
    arr[: int(im.height * 0.55), int(im.width * 0.12) : int(im.width * 0.88)] = 1
    return arr, "mock-COCO-person"


class SelectionMasks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        data = Path(self.tmp.name) / "data"
        self.enterContext(patch.object(store, "DATA", data))
        self.enterContext(patch.object(segmentation, "person_mask", fake_person))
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
        r = self.client.post("/api/photos", files={"photo": ("Crimson.jpg", self.raw, "image/jpeg")})
        self.assertEqual(r.status_code, 200, r.text[:200])
        d = r.json()
        self.origin = store.directory(d["id"])
        self.original_bytes = (self.origin / ("original." + d["ext"])).read_bytes()
        self.manifest_bytes = (self.origin / "manifest.json").read_bytes()
        self.crop_bytes = {p.name: p.read_bytes() for p in self.origin.glob("*.png")}
        return d

    def project(self, d):
        r = self.client.post("/api/design/projects", json={"origin_photo_id": d["id"]})
        self.assertEqual(r.status_code, 201, r.text[:200])
        return r.json()

    def base_array(self):
        with Image.open(io.BytesIO(self.original_bytes)) as src:
            return np.asarray(src.convert("RGB"), dtype=np.uint8)

    def mask_array(self, content):
        return masks.from_png(content, (self.doc["width"], self.doc["height"]))

    def select(self, pid, vid, tool, geometry=None, feather=0):
        body = {"version_id": vid, "tool": tool, "feather": feather}
        if geometry is not None:
            body["geometry"] = geometry
        r = self.client.post("/api/design/projects/" + pid + "/selection", json=body)
        self.assertEqual(r.status_code, 200, r.text[:250])
        return r.json()

    def preview(self, pid, vid, operation, params, feather=0, mask_base64=None):
        body = {"version_id": vid, "operation": operation, "params": params, "feather": feather}
        if mask_base64:
            body["mask_base64"] = mask_base64
        r = self.client.post("/api/design/projects/" + pid + "/preview", json=body)
        self.assertEqual(r.status_code, 200, r.text[:250])
        data = r.json()
        with Image.open(io.BytesIO(base64.b64decode(data["image_base64"]))) as src:
            image = np.asarray(src.convert("RGB"), dtype=np.uint8)
        return data, image, self.mask_array(base64.b64decode(data["mask_base64"]))

    def assert_origin_unchanged(self):
        self.assertEqual((self.origin / ("original." + self.doc["ext"])).read_bytes(), self.original_bytes)
        self.assertEqual((self.origin / "manifest.json").read_bytes(), self.manifest_bytes)
        self.assertEqual({p.name: p.read_bytes() for p in self.origin.glob("*.png")}, self.crop_bytes)

    def test_geometry_tools_undo_redo_and_history_cap(self):
        self.doc = self.upload()
        created = self.project(self.doc)
        pid, vid = created["project"]["id"], created["version"]["id"]
        w, h = self.doc["width"], self.doc["height"]

        state = self.select(pid, vid, "rectangle", {"box": [100, 100, 200, 200]})
        self.assertEqual(state["stats"]["width"], w)
        self.assertEqual(state["stats"]["height"], h)
        self.assertEqual(state["stats"]["selected_pixels"], 200 * 200)
        self.assertTrue(state["can_undo"])
        self.assertFalse(state["can_redo"])
        served = self.client.get(state["mask_url"])
        self.assertEqual(served.status_code, 200)
        rect = self.mask_array(served.content)
        self.assertEqual(rect.sum(), 40000)
        self.assertEqual(rect[100, 100], 1)
        self.assertEqual(rect[299, 299], 1)
        self.assertEqual(rect[300, 300], 0)

        brush = self.select(pid, vid, "brush", {"points": [[400, 400], [460, 400]], "radius": 10})
        self.assertGreater(brush["stats"]["selected_pixels"], 40000)
        lasso = self.select(pid, vid, "lasso", {"polygon": [[600, 600], [700, 600], [650, 720]]})
        self.assertGreater(lasso["stats"]["selected_pixels"], brush["stats"]["selected_pixels"])
        erased = self.select(pid, vid, "eraser", {"points": [[150, 150]], "radius": 20})
        self.assertLess(erased["stats"]["selected_pixels"], lasso["stats"]["selected_pixels"])
        erase_mask = self.mask_array(base64.b64decode(erased["mask_base64"]))
        self.assertEqual(erase_mask[150, 150], 0)

        undone = self.select(pid, vid, "undo")
        undo_mask = self.mask_array(base64.b64decode(undone["mask_base64"]))
        self.assertEqual(undo_mask[150, 150], 1)
        self.assertTrue(undone["can_redo"])
        redone = self.select(pid, vid, "redo")
        self.assertTrue(np.array_equal(
            self.mask_array(base64.b64decode(redone["mask_base64"])), erase_mask
        ))
        inverted = self.select(pid, vid, "invert")
        self.assertEqual(inverted["stats"]["selected_pixels"], w * h - int(erase_mask.sum()))
        cleared = self.select(pid, vid, "clear")
        self.assertEqual(cleared["stats"]["selected_pixels"], 0)
        for _ in range(24):
            cleared = self.select(pid, vid, "clear")
        self.assertLessEqual(cleared["history_depth"], masks.HISTORY_LIMIT)
        self.assert_origin_unchanged()

    def test_component_selection_uses_manifest_foreground_and_honest_hints(self):
        self.doc = self.upload()
        created = self.project(self.doc)
        pid, vid = created["project"]["id"], created["version"]["id"]
        doc = store.read(self.doc["id"])
        with Image.open(self.origin / "foreground.png") as src:
            fg = (np.asarray(src.convert("RGBA"))[:, :, 3] > 127).astype(np.uint8)
        with Image.open(self.origin / ("original." + self.doc["ext"])) as src:
            person, source = fake_person(src.convert("RGB"))
        self.assertEqual(source, "mock-COCO-person")

        expected = {
            "saree": fg,
            "background": (1 - np.maximum(fg, person)).astype(np.uint8),
            "blouse": person * (1 - fg),
            "full": np.ones(fg.shape, np.uint8),
        }
        for name, want in expected.items():
            if name == "blouse":
                want = want.copy()
                want[int(fg.shape[0] * 0.65) :, :] = 0
            state = self.select(pid, vid, "component", {"component": name})
            got = self.mask_array(base64.b64decode(state["mask_base64"]))
            self.assertTrue(np.array_equal(got, want), name)
            if name != "full":
                self.assertTrue(state["region"]["heuristic"])

        for component, part in (("border", "border"), ("pallu", "pallu"), ("body", "body"), ("embroidery", "work")):
            box = doc["parts"].get(part, {}).get("box")
            state = self.select(pid, vid, "component", {"component": component})
            got = self.mask_array(base64.b64decode(state["mask_base64"]))
            if box:
                x, y, bw, bh = box
                allowed = np.zeros(fg.shape, np.uint8)
                allowed[y : y + bh, x : x + bw] = 1
                self.assertTrue(np.array_equal(got, allowed * fg), component)
                self.assertIn("manifest.json", state["region"]["source"])
            else:
                self.assertEqual(got.sum(), 0)
                self.assertIn("draw it manually", state["hint"])

        zari = self.select(pid, vid, "component", {"component": "zari"})
        self.assertIn("not a metallic-thread certificate", zari["hint"])

        doc["parts"]["pallu"]["box"] = None
        store.save(self.origin, doc)
        self.manifest_bytes = (self.origin / "manifest.json").read_bytes()
        missing = self.select(pid, vid, "component", {"component": "pallu"})
        self.assertEqual(missing["stats"]["selected_pixels"], 0)
        self.assertIn("draw it manually", missing["hint"])
        self.assert_origin_unchanged()

    def test_preview_offline_operations_preserve_outside_mask_exact_pixels(self):
        self.doc = self.upload()
        created = self.project(self.doc)
        pid, vid = created["project"]["id"], created["version"]["id"]
        self.select(pid, vid, "rectangle", {"box": [200, 200, 300, 300]})
        base = self.base_array()
        cases = [
            ("recolour", {"hue": 35, "tint": "#8B1E3F", "strength": 0.5}),
            ("brightness", {"factor": 1.3}),
            ("contrast", {"factor": 1.25}),
            ("saturate", {"factor": 1.4}),
            ("sharpen", {"strength": 0.8}),
            ("blur", {"radius": 3}),
        ]
        for operation, params in cases:
            for feather in (0, 4):
                data, image, mask = self.preview(pid, vid, operation, params, feather)
                self.assertEqual(image.shape, base.shape)
                self.assertTrue(
                    np.array_equal(image[mask == 0], base[mask == 0]),
                    f"outside mask changed for {operation} feather={feather}",
                )
                self.assertGreater(data["stats"]["changed_pixels"], 0)
                self.assertEqual(data["editing_params"]["operation"], operation)
        self.assertEqual(len(self.client.get("/api/design/projects/" + pid).json()["versions"]), 1)
        bad = self.client.post(
            "/api/design/projects/" + pid + "/preview",
            json={"version_id": vid, "operation": "generative-inpaint", "params": {}},
        )
        self.assertEqual(bad.status_code, 422)
        self.assert_origin_unchanged()

    def test_save_preview_creates_version_mask_and_owner_isolation(self):
        self.doc = self.upload()
        created = self.project(self.doc)
        pid, vid = created["project"]["id"], created["version"]["id"]
        state = self.select(pid, vid, "rectangle", {"box": [180, 180, 260, 260]})
        data, image, mask = self.preview(pid, vid, "brightness", {"factor": 1.35}, feather=2)
        saved = self.client.post("/api/design/projects/" + pid + "/save-preview", json={
            "parent_version_id": vid,
            "label": "Brighter border",
            "image_base64": data["image_base64"],
            "mask_base64": data["mask_base64"],
            "editing_params": data["editing_params"],
            "selected_region": {"selection": state["region"], "edit": data["selected_region"]},
        })
        self.assertEqual(saved.status_code, 201, saved.text[:250])
        v2 = saved.json()
        self.assertEqual(v2["ai_model"], "offline-edit")
        self.assertIsNotNone(v2["mask_url"])
        self.assertEqual(self.client.get(v2["mask_url"]).content, base64.b64decode(data["mask_base64"]))
        with Image.open(io.BytesIO(self.client.get(v2["image_url"]).content)) as src:
            saved_rgb = np.asarray(src.convert("RGB"), dtype=np.uint8)
        self.assertTrue(np.array_equal(saved_rgb[mask == 0], self.base_array()[mask == 0]))
        self.assertGreater(int(np.any(saved_rgb != self.base_array(), axis=2).sum()), 0)
        cmp = self.client.get(
            "/api/design/projects/" + pid + "/compare?left=" + vid + "&right=" + v2["id"]
        ).json()["diff"]
        self.assertFalse(cmp["sha_equal"])
        self.assertGreater(cmp["changed_pixels"], 0)
        self.assert_origin_unchanged()

        with patch.dict(os.environ, {"DHAAGA_PUBLIC": "1"}):
            accounts.RATES.clear()
            self.assertEqual(
                self.client.post("/api/auth/register", json={"username": "sel_a", "password": "password-one"}).status_code,
                200,
            )
            own = self.client.post("/api/sample/flat").json()
            own_project = self.project(own)
            opid, ovid = own_project["project"]["id"], own_project["version"]["id"]
            self.select(opid, ovid, "rectangle", {"box": [50, 50, 80, 80]})
            self.client.post("/api/auth/logout")
            accounts.RATES.clear()
            self.assertEqual(
                self.client.post("/api/auth/register", json={"username": "sel_b", "password": "password-two"}).status_code,
                200,
            )
            self.assertEqual(self.client.get("/api/design/projects/" + opid + "/selection?version_id=" + ovid).status_code, 404)
            self.assertEqual(
                self.client.get("/api/design/projects/" + opid + "/selection/mask?version_id=" + ovid).status_code,
                404,
            )
            self.assertEqual(
                self.client.post("/api/design/projects/" + opid + "/selection", json={
                    "version_id": ovid, "tool": "invert",
                }).status_code,
                404,
            )
            self.assertEqual(
                self.client.post("/api/design/projects/" + opid + "/preview", json={
                    "version_id": ovid, "operation": "brightness", "params": {"factor": 1.2},
                }).status_code,
                404,
            )
            self.assertEqual(
                self.client.request("DELETE", "/api/design/projects/" + opid + "/selection?version_id=" + ovid).status_code,
                404,
            )
            self.assertEqual(
                self.client.post("/api/design/projects/" + opid + "/save-preview", json={
                    "parent_version_id": ovid, "label": "Intruder", "image_base64": "AAAA", "mask_base64": "AAAA",
                }).status_code,
                404,
            )

    def test_invalid_geometry_and_session_cleanup(self):
        self.doc = self.upload()
        created = self.project(self.doc)
        pid, vid = created["project"]["id"], created["version"]["id"]
        url = "/api/design/projects/" + pid + "/selection"
        for tool, geometry in (
            ("rectangle", {"box": [10, 10, -5, 20]}),
            ("brush", {"points": [[10, 10]], "radius": 999}),
            ("lasso", {"polygon": [[1, 1], [2, 2]]}),
            ("component", {"component": "unknown"}),
            ("unknown", {}),
        ):
            r = self.client.post(url, json={"version_id": vid, "tool": tool, "geometry": geometry})
            self.assertIn(r.status_code, (400, 422), (tool, r.text[:150]))
        self.assertEqual(
            self.client.post(url, json={"version_id": vid, "tool": "undo"}).status_code, 400
        )
        self.select(pid, vid, "rectangle", {"box": [10, 10, 40, 40]})
        self.assertEqual(self.client.delete(url + "?version_id=" + vid).status_code, 200)
        state = self.client.get(url + "?version_id=" + vid).json()
        self.assertEqual(state["stats"]["selected_pixels"], 0)
        with db.connect() as conn:
            self.assertEqual(
                conn.execute("SELECT COUNT(*) FROM selection_sessions WHERE version_id = ?", (vid,)).fetchone()[0],
                0,
            )
        self.assert_origin_unchanged()


if __name__ == "__main__":
    unittest.main()
