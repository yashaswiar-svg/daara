"""Illustrative regional drape presets and GLB integrity checks."""

import hashlib
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch
import tempfile

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from studio import store, tailor
from studio.app import app

STYLES = ("nivi", "seedha", "atpoure", "nauvari")


def glb_parts(data):
    n = int.from_bytes(data[12:16], "little")
    spec = json.loads(data[20 : 20 + n])
    return spec, data[28 + n :]


class Drapes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(self.tmp.name)))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_registry_and_geometry(self):
        self.assertEqual(set(tailor.DRAPES), set(STYLES))
        hashes = {}
        for style in STYLES:
            data = tailor.model(style=style)
            self.assertEqual(data[:4], b"glTF")
            self.assertEqual(int.from_bytes(data[8:12], "little"), len(data))
            spec, binary = glb_parts(data)
            meshes = {
                m["name"]: m["primitives"][0]["attributes"] for m in spec["meshes"]
            }
            for name, attrs in meshes.items():
                for key in ("POSITION", "NORMAL"):
                    acc = spec["accessors"][attrs[key]]
                    view = spec["bufferViews"][acc["bufferView"]]
                    arr = np.frombuffer(
                        binary,
                        dtype="<f4",
                        count=view["byteLength"] // 4,
                        offset=view.get("byteOffset", 0),
                    ).reshape(acc["count"], -1)
                    self.assertTrue(np.isfinite(arr).all(), (style, name, key))
                    self.assertLess(abs(arr).max(), 3, (style, name, key))
            for im in spec["images"]:
                view = spec["bufferViews"][im["bufferView"]]
                a = view["byteOffset"]
                Image.open(
                    io.BytesIO(binary[a : a + view["byteLength"]])
                ).verify()
            hashes[style] = hashlib.sha256(data).hexdigest()
        self.assertEqual(len(set(hashes.values())), len(STYLES))

    def test_api_and_assistant_styles(self):
        doc = self.client.post("/api/sample/flat").json()
        base = "/api/photos/" + doc["id"]
        for style in STYLES:
            r = self.client.get(base + "/model/" + style)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.content[:4], b"glTF")
        self.assertEqual(self.client.get(base + "/model/unknown").status_code, 422)
        for phrase, expected in (
            ("Try Bengali drape", "atpoure"),
            ("Try Atpoure", "atpoure"),
            ("Try Maharashtrian drape", "nauvari"),
            ("Try Nauvari", "nauvari"),
            ("Try Gujarati drape", "seedha"),
            ("Try Nivi drape", "nivi"),
        ):
            r = self.client.post(base + "/assistant", json={"text": phrase})
            self.assertEqual(r.status_code, 200, phrase)
            self.assertEqual(r.json()["drape"], expected, phrase)


if __name__ == "__main__":
    unittest.main()
