"""Offline acceptance tests. Run from the package root with unittest discover -s tests."""

import asyncio
import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from PIL import Image

from studio import products, store, vision, webfetch
from studio.app import app


class Studio(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = patch.object(store, "DATA", Path(self.tmp.name))
        self.data.start()
        self.client = TestClient(app)
        self.raw = (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes()
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(self.data.stop)
        self.addCleanup(self.client.close)

    def upload(self):
        r = self.client.post(
            "/api/photos", files={"photo": ("Crimson.jpg", self.raw, "image/jpeg")}
        )
        self.assertEqual(r.status_code, 200, r.text[:100])
        self.url = "/api/photos/" + r.json()["id"]
        return r.json()

    def test_ui_and_status(self):
        for url in [
            "/",
            "/ui.js",
            "/ui.css",
            "/stage/",
            "/stage/app.js",
            "/stage/silk.glsl",
            "/api/status",
            "/api/docs",
        ]:
            self.assertEqual(self.client.get(url).status_code, 200, url)

    def test_crops_are_original_pixels(self):
        d = self.upload()
        self.assertEqual(self.client.get(self.url + "/original").content, self.raw)
        self.assertEqual(d["layout"], "flat")
        self.assertEqual(d["parts"]["border"]["box"][1] > 850, True)
        self.assertGreater(d["parts"]["pallu"]["box"][0], 1350)
        source = Image.open(io.BytesIO(self.raw)).convert("RGB")
        z = zipfile.ZipFile(io.BytesIO(self.client.get(self.url + "/bundle").content))
        self.assertIsNone(z.testzip())
        self.assertEqual(len(z.namelist()), 7)
        for key in vision.PARTS:
            x, y, w, h = d["parts"][key]["box"]
            im = Image.open(io.BytesIO(z.read(key + ".png")))
            self.assertEqual(im.size, (w, h))
            self.assertEqual(im.tobytes(), source.crop((x, y, x + w, y + h)).tobytes())
        self.assertEqual(self.client.get("/api/photos").json()[0]["id"], d["id"])

    def test_correct_hide_restore_and_delete(self):
        self.upload()
        edit = self.url + "/regions/work"
        self.assertEqual(
            self.client.put(
                edit, json={"revision": 1, "box": [-5, 0, 80, 90]}
            ).status_code,
            400,
        )
        b = [183, 239, 195, 160]
        r = self.client.put(edit, json={"revision": 1, "box": b})
        self.assertEqual(r.json()["parts"]["work"]["box"], b)
        self.assertEqual(
            self.client.put(edit, json={"revision": 1, "box": None}).status_code, 400
        )
        self.client.put(edit, json={"revision": 2, "box": None})
        self.assertEqual(self.client.get(self.url + "/image/work").status_code, 404)
        z = zipfile.ZipFile(io.BytesIO(self.client.get(self.url + "/bundle").content))
        self.assertNotIn("work.png", z.namelist())
        self.assertEqual(
            self.client.put(edit, json={"revision": 3, "box": b}).status_code, 200
        )
        self.assertEqual(self.client.delete(self.url).status_code, 200)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get("/api/photos").json(), [])

    def test_mcp_commands_and_clarity(self):
        self.upload()

        def cmd(text):
            return self.client.post(self.url + "/assistant", json={"text": text})

        p = self.url + "/image/border"
        before = self.client.get(p).content
        self.assertTrue(cmd("Show my border with more clarity").json()["clarity"])
        self.assertNotEqual(before, self.client.get(p + "?clarity=true").content)
        self.assertEqual(before, self.client.get(p).content)
        self.assertEqual(cmd("Try Gujarati drape").json()["drape"], "seedha")
        self.assertEqual(cmd("Buy the saree").status_code, 400)

    def test_redetect_preserves_confirmed_crops(self):
        self.upload()
        doc = self.client.get(self.url).json()
        b = [183, 239, 195, 160]
        self.client.put(self.url + "/regions/work", json={"revision": 1, "box": b})
        r = self.client.post(self.url + "/detect", json={"revision": 2})
        self.assertEqual(r.status_code, 200)
        doc2 = r.json()
        self.assertEqual(doc2["revision"], 3)
        self.assertEqual(doc2["parts"]["work"]["box"], b)
        self.assertEqual(doc2["parts"]["work"]["state"], "confirmed")
        # stale revision rejected
        self.assertEqual(
            self.client.post(self.url + "/detect", json={"revision": 2}).status_code,
            400,
        )

    def test_models_and_replacement(self):
        self.upload()

        def glb(style, query=""):
            data = self.client.get(self.url + "/model/" + style + query).content
            self.assertEqual(data[:4], b"glTF")
            self.assertEqual(int.from_bytes(data[8:12], "little"), len(data))
            n = int.from_bytes(data[12:16], "little")
            spec = json.loads(data[20 : 20 + n])
            for im in spec["images"]:
                view = spec["bufferViews"][im["bufferView"]]
                a = 28 + n + view["byteOffset"]
                Image.open(io.BytesIO(data[a : a + view["byteLength"]])).verify()
            return data

        v1 = glb("nivi")
        self.assertNotEqual(v1, glb("seedha"))
        fitted = glb("nivi", "?height=180&bust=100&waist=84&hips=110&shoulder=44&sleeve=30")
        self.assertNotEqual(v1, fitted)
        self.client.put(
            self.url + "/regions/body",
            json={"revision": 1, "box": [200, 200, 118, 109]},
        )
        self.assertNotEqual(v1, glb("nivi"))
        self.client.put(self.url + "/regions/body", json={"revision": 2, "box": None})
        self.assertEqual(self.client.get(self.url + "/model/nivi").status_code, 400)

    def test_worn_and_portrait(self):
        d = self.client.post("/api/sample/worn").json()
        self.assertEqual(d["layout"], "worn")
        self.assertGreater(d["parts"]["border"]["box"][1], 650)
        r = self.client.post(
            "/api/portrait",
            files={
                "photo": (
                    "portrait.png",
                    (store.ROOT / "samples" / "Portrait.png").read_bytes(),
                )
            },
        )
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Image.open(io.BytesIO(r.content)).size, (400, 440))
        self.assertEqual(len(store.history()), 1)

    def test_bad_input_and_separate_cloud_opt_in(self):
        self.assertEqual(
            self.client.post(
                "/api/photos", files={"photo": ("bad.jpg", b"no pixels")}
            ).status_code,
            400,
        )
        self.assertEqual(self.client.get("/api/photos/unknown").status_code, 404)
        for link in [
            "http://www.myntra.com/",
            "https://localhost",
            "https://www.myntra.com.example.org",
            "https://www.myntra.com@localhost/",
            "https://assets.myntassets.com:8123/photo",
        ]:
            self.assertEqual(
                self.client.post("/api/import", json={"url": link}).status_code, 400
            )
        self.assertEqual(
            self.client.get(
                "/api/photos", headers={"Origin": "https://example.org"}
            ).status_code,
            403,
        )
        with patch.dict(os.environ, {"OPENAI_API_KEY": "", "DHAAGA_BUCKET": ""}):
            self.assertFalse(self.client.get("/api/status").json()["vision"])
            self.assertEqual(
                self.client.post(
                    "/api/photos",
                    data={"cloud": "true"},
                    files={"photo": ("photo.jpg", self.raw)},
                ).status_code,
                400,
            )
            self.assertEqual(self.client.get("/api/photos").json(), [])

    def test_product_parser_offline(self):
        meta = products.Metadata()
        meta.feed(
            '<meta content="https://assets.myntassets.com/p.jpg" property="og:image">'
        )
        self.assertEqual(meta.photos, ["https://assets.myntassets.com/p.jpg"])
        self.assertEqual(webfetch.normal_url(meta.photos[0]), meta.photos[0])

    def test_mcp_stdio(self):
        async def run():
            p = StdioServerParameters(
                command=sys.executable,
                args=["-m", "studio.tools"],
                cwd=str(store.ROOT),
                env={"DHAAGA_DATA": self.tmp.name},
            )
            async with stdio_client(p) as (reader, writer):
                async with ClientSession(reader, writer) as s:
                    await s.initialize()
                    names = {tool.name for tool in (await s.list_tools()).tools}
                    self.assertEqual(len(names), 10)
                    for expected in (
                        "import_product_link",
                        "saree_library_lookup",
                        "compare_sarees_mcp",
                        "classify_saree_input",
                    ):
                        self.assertIn(expected, names)
                    result = await s.call_tool("analyse_saree", {"sample": "flat"})
                    self.assertFalse(result.isError)
                    uid = store.history()[0]["id"]
                    r = await s.call_tool(
                        "get_detail", {"photo_id": uid, "part": "border"}
                    )
                    self.assertEqual(r.content[0].type, "image")

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
