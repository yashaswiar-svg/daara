"""End-to-end link import to 3D view checks, including natural assistant phrasing."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import products, store, tools, webfetch
from studio.app import app

URL = (
    "https://www.amazon.in/dp/B09ZLLDSDQ?lv=shuf&smid=A1WYWER0W24N8S"
    "&source=ps-sl-shoppingads-lpcontext&channelId=462"
    "&ref_=nav_ya_signin&plpRedirect=mhFallback&th=1&psc=1"
)
IMAGE = "https://m.media-amazon.com/images/I/71AlifaJacquard._SL1500_.jpg"
PAGE = """<html><head>
<title>Yashika Womens Jacquard Art Silk Standard Length Saree</title>
<script type="application/ld+json">
{"@type":"Product","name":"Yashika Womens Jacquard Art Silk Standard Length Saree",
 "brand":{"name":"Yashika"},"color":"Alifa Pink",
 "image":["https://m.media-amazon.com/images/I/71AlifaJacquard._SL1500_.jpg"]}
</script></head><body></body></html>"""


class LinkTo3D(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.enterContext(patch.object(products, "_previews", {}))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.worn = (store.ROOT / "samples" / store.SAMPLES["worn"]).read_bytes()

    def shop(self, url, *, image_only=False, deadline=None):
        if not image_only:
            self.assertTrue(url.startswith("https://www.amazon.in/dp/B09ZLLDSDQ"))
            return url, "text/html", PAGE.encode()
        self.assertEqual(url, IMAGE)
        return url, "image/jpeg", self.worn

    def import_link(self):
        with patch.object(webfetch, "fetch", side_effect=self.shop):
            r = self.client.post("/api/links/preview", json={"url": URL})
            self.assertEqual(r.status_code, 200, r.text[:120])
            ticket = r.json()["ticket"]
            return self.client.post(
                "/api/import", json={"ticket": ticket, "index": 0}
            )

    def test_link_import_builds_real_3d_glbs(self):
        r = self.import_link()
        self.assertEqual(r.status_code, 200, r.text[:120])
        doc = r.json()
        uid = doc["id"]
        self.assertEqual(doc["product"]["store"], "Amazon")
        self.assertTrue(doc["parts"]["body"]["box"])
        for style in ("nivi", "seedha", "atpoure", "nauvari"):
            glb = self.client.get(f"/api/photos/{uid}/model/{style}")
            self.assertEqual(glb.status_code, 200, style)
            self.assertEqual(glb.content[:4], b"glTF")
            end = 20 + int.from_bytes(glb.content[12:16], "little")
            spec = json.loads(glb.content[20:end])
            names = {m.get("name") for m in spec["materials"]}
            self.assertTrue(
                {"Body", "Wrap", "Sleeve", "Pallu"}.issubset(names), style
            )
            images = spec.get("images", [])
            self.assertGreaterEqual(len(images), 4, style)
            for image in images:
                view = spec["bufferViews"][image["bufferView"]]
                self.assertGreater(view["byteLength"], 1000)

    def test_natural_3d_phrases_open_stage(self):
        r = self.import_link()
        self.assertEqual(r.status_code, 200, r.text[:120])
        base = "/api/photos/" + r.json()["id"] + "/assistant"
        for phrase in (
            "Show in 3D",
            "3d view",
            "Try on",
            "Display saree",
            "Show the saree",
            "Preview on the mannequin",
        ):
            with self.subTest(phrase=phrase):
                reply = self.client.post(base, json={"text": phrase})
                self.assertEqual(reply.status_code, 200, reply.text[:120])
                self.assertEqual(reply.json()["action"], "stage")

        bad = self.client.post(base, json={"text": "not showing"})
        self.assertEqual(bad.status_code, 400)
        self.assertIn("Show in 3D", bad.json()["detail"])

    def test_3d_iframe_allowed_by_security_headers(self):
        for path in ("/", "/stage/"):
            with self.subTest(path=path):
                r = self.client.get(path)
                self.assertEqual(r.status_code, 200)
                self.assertEqual(r.headers["x-frame-options"], "SAMEORIGIN")
                csp = r.headers["content-security-policy"]
                self.assertIn("frame-ancestors 'self'", csp)
                self.assertIn("frame-src 'self'", csp)
                self.assertIn("connect-src 'self' blob:", csp)
        for path in (
            "/stage/app.js",
            "/stage/lib/GLTFLoader.js",
            "/stage/lib/three.module.min.js",
            "/stage/lib/BufferGeometryUtils.js",
            "/stage/silk.glsl",
            "/api/photos/sample/model/nivi",
        ):
            with self.subTest(path=path):
                r = self.client.get(path)
                self.assertEqual(r.status_code, 200, path)
                self.assertIn("frame-ancestors 'self'", r.headers["content-security-policy"])
        self.assertEqual(
            self.client.get("/api/photos/sample/model/nivi").content[:4], b"glTF"
        )


if __name__ == "__main__":
    unittest.main()
