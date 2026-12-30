"""Contract tests using local fakes. No external accounts or network."""

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import httpx

from studio import integrations, products, store, vision, webfetch


class Optional(unittest.TestCase):
    def test_cloud_coordinates_and_hidden_details(self):
        im, _ = vision.decode(
            (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes()
        )
        grid = {
            k: dict(visible=k != "pallu", x=100, y=50, width=200, height=300)
            for k in vision.PARTS[1:]
        }
        response = Mock()
        response.json.return_value = {
            "output": [{"content": [{"type": "output_text", "text": json.dumps(grid)}]}]
        }
        with (
            patch.dict(os.environ, {"OPENAI_API_KEY": "test-only"}),
            patch.object(httpx, "post", return_value=response) as call,
        ):
            regions = integrations.vision_boxes(im)
            self.assertEqual(regions["body"]["box"], [210, 54, 420, 324])
            self.assertEqual(regions["pallu"]["state"], "hidden")
            self.assertFalse(call.call_args.kwargs["json"]["store"])

    def test_link_import_and_offsite_redirect(self):
        sample = (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes()

        def fake(url, **kwargs):
            if url == "https://www.myntra.com/demo":
                return (
                    url,
                    "text/html",
                    b'<meta property="og:image" content="https://assets.myntassets.com/demo.jpg">',
                )
            self.assertEqual(url, "https://assets.myntassets.com/demo.jpg")
            return url, "image/jpeg", sample

        with patch.object(webfetch, "fetch", fake):
            self.assertEqual(
                products.inspect("https://www.myntra.com/demo").photos[0].raw, sample
            )
        with patch.object(webfetch, "PublicConnection") as connection:
            r = connection.return_value.getresponse.return_value
            r.status = 301
            r.getheader.return_value = "https://localhost/unsafe"
            with self.assertRaises(ValueError):
                webfetch.fetch("https://www.myntra.com/demo")
            self.assertEqual(connection.return_value.request.call_count, 1)

    def test_firebase_backup_paths(self):
        try:
            import firebase_admin
            from firebase_admin import firestore, storage
        except ImportError:
            self.skipTest("Optional Firebase SDK is not installed.")
        bucket = Mock()
        bucket.name = "test-bucket"

        def blob(name):
            b = Mock()
            b.name = name
            return b

        bucket.blob.side_effect = blob
        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(store, "DATA", Path(temp)),
            patch.dict(
                os.environ, {"DHAAGA_BUCKET": "test-bucket", "DHAAGA_OWNER_ID": "test"}
            ),
            patch.object(firebase_admin, "initialize_app"),
            patch.object(storage, "bucket", return_value=bucket),
            patch.object(firestore, "client") as database,
        ):
            d = store.create(
                (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes(),
                "sample.jpg",
            )
            result = integrations.sync_firebase(d, store.directory(d["id"]))
            self.assertEqual(result["uploaded"], 7)
            record = database.return_value.collection.return_value.document.return_value.collection.return_value.document.return_value
            data = record.set.call_args.args[0]
            self.assertEqual(
                data["files"]["original.jpg"],
                "gs://test-bucket/dhaaga/test/" + d["id"] + "/v1/original.jpg",
            )
