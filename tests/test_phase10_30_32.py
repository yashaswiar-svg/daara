"""Phase 10.30-10.32 tests: collections, side-by-side compare, NL recolour parser, and MCP tools."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import store, tools
from studio.app import app


class Phase1030To1032Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_collections_and_compare_routes(self):
        s1 = self.client.post("/api/sample/flat").json()["id"]
        s2 = self.client.post("/api/sample/worn").json()["id"]

        fav = self.client.post(f"/api/collections/favourite/{s1}")
        self.assertEqual(fav.status_code, 200)
        self.assertIn(s1, fav.json()["favourites"])

        rec = self.client.post(f"/api/collections/recent/{s2}")
        self.assertEqual(rec.status_code, 200)
        self.assertEqual(rec.json()["recent"][0]["uid"], s2)

        col = self.client.get("/api/collections")
        self.assertEqual(col.status_code, 200)
        self.assertIn(s1, col.json()["favourites"])

        cmp_res = self.client.post("/api/collections/compare", json={"uids": [s1, s2]})
        self.assertEqual(cmp_res.status_code, 200)
        self.assertEqual(cmp_res.json()["count"], 2)

    def test_nl_recolour_parse_and_new_mcp_tools(self):
        r = self.client.post(
            "/api/recolour/parse",
            json={"prompt": "change body to emerald green and keep gold border"},
        )
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertEqual(body["part"], "body")
        self.assertEqual(body["hex"], "#046307")
        self.assertIn("border", body["preserve"])

        bad = self.client.post("/api/recolour/parse", json={"prompt": "hello world"})
        self.assertEqual(bad.status_code, 422)

        lib = tools.saree_library_lookup(query="banarasi")
        self.assertGreaterEqual(lib["count"], 1)

        s1 = self.client.post("/api/sample/flat").json()["id"]
        cls_res = tools.classify_saree_input(s1)
        self.assertIn("input_type", cls_res)


if __name__ == "__main__":
    unittest.main()
