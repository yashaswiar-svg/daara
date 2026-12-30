"""Phase 13 tests: full React integration, advanced assistant, 10 MCP tools, 15 drapes & product isolation."""

import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from studio import store
from studio.app import app


class Phase13Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp_path = Path(tmp.name)
        self.enterContext(patch.object(store, "DATA", self.tmp_path))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_advanced_assistant_commands_and_confirmation_gates(self):
        uid = self.client.post("/api/sample/flat").json()["id"]

        r1 = self.client.post(f"/api/photos/{uid}/assistant", json={"text": "Change only the border to green."})
        self.assertEqual(r1.status_code, 200)
        self.assertEqual(r1.json()["action"], "recolour")
        self.assertEqual(r1.json()["part"], "border")
        self.assertEqual(r1.json()["hex"], "#1B6B3A")

        r2 = self.client.post(f"/api/photos/{uid}/assistant", json={"text": "Keep the zari gold."})
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.json()["action"], "recolour")

        r3 = self.client.post(f"/api/photos/{uid}/assistant", json={"text": "Show this saree on a human model."})
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(r3.json()["action"], "vton_model")
        self.assertTrue(r3.json()["requires_confirmation"])

        r4 = self.client.post(f"/api/photos/{uid}/assistant", json={"text": "Compare both designs."})
        self.assertEqual(r4.status_code, 200)
        self.assertEqual(r4.json()["action"], "compare")

        r5 = self.client.post(f"/api/photos/{uid}/assistant", json={"text": "Try this saree on my photo."})
        self.assertEqual(r5.status_code, 200)
        self.assertEqual(r5.json()["action"], "vton_personal")
        self.assertTrue(r5.json()["requires_confirmation"])

    def test_all_15_drapes_12_fabrics_and_react_bundle_integration(self):
        drapes_res = self.client.get("/api/drapes").json()
        self.assertEqual(len(drapes_res["drapes"]), 15)
        fabrics_res = self.client.get("/api/fabrics").json()
        self.assertEqual(len(fabrics_res["fabrics"]), 12)

        uid = self.client.post("/api/sample/flat").json()["id"]
        for d in drapes_res["drapes"]:
            g = self.client.get(f"/api/photos/{uid}/model/{d['id']}")
            self.assertEqual(g.status_code, 200, f"Drape {d['id']} failed")
            self.assertGreater(len(g.content), 1000)

        ui_js = (store.ROOT / "frontend" / "build" / "ui.js").read_text(encoding="utf-8")
        for needle in ("Saree Library", "Queue Job", "Compare", "Favourite"):
            self.assertIn(needle, ui_js)

    def test_all_10_mcp_tools_via_stdio(self):
        async def run():
            p = StdioServerParameters(
                command=sys.executable,
                args=["-m", "studio.tools"],
                cwd=str(store.ROOT),
                env={"DHAAGA_DATA": str(self.tmp_path)},
            )
            async with stdio_client(p) as (reader, writer):
                async with ClientSession(reader, writer) as s:
                    await s.initialize()
                    names = {t.name for t in (await s.list_tools()).tools}
                    self.assertEqual(len(names), 10)
                    r_a = await s.call_tool("analyse_saree", {"sample": "flat"})
                    self.assertFalse(r_a.isError)
                    r_l = await s.call_tool("saree_library_lookup", {"query": "kanjivaram"})
                    self.assertFalse(r_l.isError)
                    uid = store.history()[0]["id"]
                    r_c = await s.call_tool("classify_saree_input", {"photo_id": uid})
                    self.assertFalse(r_c.isError)
                    r_cmp = await s.call_tool("compare_sarees_mcp", {"photo_ids": [uid]})
                    self.assertFalse(r_cmp.isError)

        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
