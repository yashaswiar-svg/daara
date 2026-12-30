"""Phase 11 tests: local SEO routes, sitemap.xml, robots.txt, JSON-LD, and 7-language metadata."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import store
from studio.app import app


class Phase11SeoTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_robots_sitemap_locales_and_audit(self):
        rb = self.client.get("/robots.txt")
        self.assertEqual(rb.status_code, 200)
        self.assertIn("Sitemap:", rb.text)

        sm = self.client.get("/sitemap.xml")
        self.assertEqual(sm.status_code, 200)
        self.assertIn("<urlset", sm.text)
        self.assertIn("/sarees/kanjivaram", sm.text)

        loc = self.client.get("/api/seo/locales")
        self.assertEqual(loc.status_code, 200)
        self.assertEqual(len(loc.json()["locales"]), 7)

        au = self.client.get("/api/seo/audit")
        self.assertEqual(au.status_code, 200)
        self.assertFalse(au.json()["published"])
        self.assertIsNone(au.json()["traffic_metrics"])

    def test_product_seo_json_ld(self):
        uid = self.client.post("/api/sample/flat").json()["id"]
        res = self.client.get(f"/api/photos/{uid}/seo")
        self.assertEqual(res.status_code, 200)
        body = res.json()
        types = [item["@type"] for item in body["json_ld"]]
        self.assertEqual(types, ["Product", "Organization", "WebSite"])


if __name__ == "__main__":
    unittest.main()
