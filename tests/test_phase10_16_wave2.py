"""Phase 10.16 Wave 2 tests: product edge cases, sequential 3D isolation, multi-image roles, perspective."""

import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from PIL import Image

from studio import multiimage, patterns, products, store, webfetch
from studio.app import app


class Phase1016Wave2Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.enterContext(patch.object(products, "_previews", {}))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_sequential_imports_never_reuse_stale_3d_glb(self):
        buf1 = io.BytesIO()
        Image.new("RGB", (320, 320), (180, 20, 40)).save(buf1, "PNG")
        buf2 = io.BytesIO()
        Image.new("RGB", (320, 320), (20, 40, 180)).save(buf2, "PNG")

        r1 = self.client.post("/api/photos", files={"photo": ("red.png", buf1.getvalue(), "image/png")})
        r2 = self.client.post("/api/photos", files={"photo": ("blue.png", buf2.getvalue(), "image/png")})
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r2.status_code, 200)
        id1, id2 = r1.json()["id"], r2.json()["id"]
        self.assertNotEqual(id1, id2)

        g1 = self.client.get(f"/api/photos/{id1}/model/nivi")
        g2 = self.client.get(f"/api/photos/{id2}/model/nivi")
        self.assertEqual(g1.status_code, 200)
        self.assertEqual(g2.status_code, 200)
        self.assertNotEqual(g1.content, g2.content)

    def test_missing_metadata_and_restricted_site_handling(self):
        # Restricted site title triggers Unavailable -> notice in preview
        restricted_html = b"<html><head><title>Access Denied</title></head><body></body></html>"
        with patch.object(webfetch, "fetch", return_value=("https://www.ajio.com/p/123", "text/html", restricted_html)):
            r = self.client.post("/api/links/preview", json={"url": "https://www.ajio.com/p/123"})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["photos"], [])
            self.assertIn("sign-in", r.json()["notice"].lower())

        # Missing metadata still extracts og:image cleanly
        minimal_html = b'<html><head><meta property="og:image" content="https://m.media-amazon.com/images/I/x.jpg"></head></html>'
        flat = (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes()

        def fake_fetch(url, *, image_only=False, deadline=None):
            if not image_only:
                return "https://www.amazon.in/dp/B000000001", "text/html", minimal_html
            return url, "image/jpeg", flat

        with patch.object(webfetch, "fetch", side_effect=fake_fetch):
            r = self.client.post("/api/links/preview", json={"url": "https://www.amazon.in/dp/B000000001"})
            self.assertEqual(r.status_code, 200)
            self.assertEqual(len(r.json()["photos"]), 1)

    def test_multi_image_roles_and_perspective_rectify(self):
        flat = (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes()
        res = multiimage.analyse_multi_images([flat])
        self.assertTrue(res["photo_roles"])
        self.assertIn("role", res["photo_roles"][0])
        self.assertEqual(res["components"]["body"]["review_status"], "needs_review")

        im = Image.new("RGB", (200, 200), (140, 20, 40))
        warped = patterns.perspective_rectify_quad(
            im, [[10, 10], [180, 20], [170, 170], [20, 160]], out_size=(128, 128)
        )
        self.assertEqual(warped.size, (128, 128))


if __name__ == "__main__":
    unittest.main()
