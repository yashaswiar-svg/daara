"""Run product link acceptance tests with recorded-format HTML and local photos."""

import gzip
import io
import json
import socket
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from studio import products, store, tools, webfetch
from studio.app import app

PAGE = "https://www.meesho.com/saree/p/abc?pid=RED&ref=tracking&utm_source=story"
LISTING = b"""
<title>Product</title>
<script type="application/ld+json">
{"@graph":[{"@type":"BreadcrumbList"}, {"@type":"Product",
 "name":"Crimson brocade saree", "brand":{"name":"Sample Weaver"},
 "color":"Crimson", "sku":"R01",
 "additionalProperty":[{"name":"Saree Fabric","value":"Silk blend"}],
 "offers":[{"@type":"Offer","price":2049,"priceCurrency":"INR"}],
 "image":[{"@type":"ImageObject","contentUrl":"//images.meeshocdn.com/worn.png"},
 "/gallery/flat.jpg"]}]}
</script>
<meta property="og:image" content="/gallery/flat.jpg">
<img src="/related" class="similar-product">
"""


class LinkFlow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.enterContext(patch.object(products, "_previews", {}))
        self.client = TestClient(app)
        self.addCleanup(self.client.close)
        self.flat = (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes()
        self.worn = (store.ROOT / "samples" / store.SAMPLES["worn"]).read_bytes()

    def shop(self, url, *, image_only=False, deadline=None):
        if url == PAGE:
            self.assertFalse(image_only)
            return url, "text/html", LISTING
        self.assertTrue(image_only)
        if url == "https://images.meeshocdn.com/worn.png":
            return url, "image/png", self.worn
        self.assertEqual(url, "https://www.meesho.com/gallery/flat.jpg")
        return url, "image/jpeg", self.flat

    def test_preview_choose_second_original_then_edit_save_and_try_on(self):
        with patch.object(webfetch, "fetch", side_effect=self.shop) as fetch:
            r = self.client.post("/api/links/preview", json={"url": PAGE})
            self.assertEqual(r.status_code, 200, r.text[:80])
            data = r.json()
            self.assertEqual(len(data["photos"]), 2)
            self.assertTrue(
                data["photos"][0]["thumb"].startswith("data:image/jpeg;base64,")
            )
            self.assertEqual(self.client.get("/api/photos").json(), [])
            self.assertEqual(fetch.call_count, 3)
            self.assertEqual(
                data["product"],
                {
                    "store": "Meesho",
                    "host": "www.meesho.com",
                    "kind": "product",
                    "url": PAGE.split("&")[0],
                    "title": "Crimson brocade saree",
                    "brand": "Sample Weaver",
                    "price": "2049",
                    "currency": "INR",
                    "fabric": "Silk blend",
                    "colour": "Crimson",
                    "sku": "R01",
                },
            )
            payload = {"ticket": data["ticket"], "index": 1, "layout": "flat"}
            bad = self.client.post("/api/import", json={**payload, "index": 3})
            self.assertEqual(bad.status_code, 400)
            r = self.client.post("/api/import", json=payload)
            self.assertEqual(r.status_code, 200, r.text[:150])
            self.assertEqual(fetch.call_count, 3)
            self.assertEqual(
                self.client.post("/api/import", json=payload).status_code, 400
            )
        doc = r.json()
        self.assertEqual(doc["product"]["photo_number"], 2)
        self.assertEqual(doc["product"]["source"], "link")
        self.assertEqual(doc["width"], data["photos"][1]["width"])
        path = "/api/photos/" + doc["id"]
        self.assertEqual(self.client.get(path + "/original").content, self.flat)
        self.assertEqual(len(doc["parts"]), 6)
        edit = self.client.put(
            path + "/regions/border",
            json={"box": [10, 900, 520, 110], "revision": doc["revision"]},
        )
        self.assertEqual(edit.status_code, 200, edit.text[:80])
        self.assertEqual(
            self.client.get("/api/photos").json()[0]["product"], doc["product"]
        )
        archive = self.client.get(path + "/bundle").content
        with zipfile.ZipFile(io.BytesIO(archive)) as z:
            self.assertEqual(
                json.loads(z.read("manifest.json"))["product"], doc["product"]
            )
        self.assertEqual(self.client.get(path + "/model/nivi").content[:4], b"glTF")

    def test_blocked_shop_allows_local_photo_and_keeps_link(self):
        url = "https://www.amazon.in/dp/ABCD123456?tag=affiliate"
        with patch.object(
            webfetch, "fetch", side_effect=webfetch.Unavailable("Access restricted.")
        ):
            data = self.client.post("/api/links/preview", json={"url": url}).json()
        self.assertEqual(data["photos"], [])
        self.assertIn("restricted", data["notice"])
        r = self.client.post(
            "/api/photos",
            data={"ticket": data["ticket"]},
            files={"photo": ("my.jpg", self.flat, "image/jpeg")},
        )
        self.assertEqual(r.status_code, 200)
        p = r.json()["product"]
        self.assertEqual(p["store"], "Amazon")
        self.assertEqual(p["url"], url.split("?")[0])
        self.assertEqual(p["source"], "upload")
        self.assertNotIn("price", p)

    def test_direct_image_legacy_and_mcp(self):
        url = "https://cdn.weaver.shop/images/red.jpg"
        with patch.object(
            webfetch, "fetch", return_value=(url, "image/jpeg", self.flat)
        ):
            d = self.client.post("/api/import", json={"url": url}).json()
        self.assertEqual(d["product"]["kind"], "image")
        self.assertEqual(d["product"]["url"], url)
        with patch.object(webfetch, "fetch", side_effect=self.shop):
            doc = tools.import_product_link(PAGE, photo_number=2)
        self.assertEqual(doc["product"]["photo_number"], 2)
        self.assertEqual(doc["product"]["store"], "Meesho")
        self.assertEqual(
            (store.directory(doc["id"]) / "original.jpg").read_bytes(), self.flat
        )

    def test_unavailable_image_and_expiry(self):
        url = "https://handloom.shop/product"
        with patch.object(
            webfetch,
            "fetch",
            side_effect=[
                (
                    url,
                    "text/html",
                    b'<meta property="og:image" content="/missing.jpg">',
                ),
                (url, "image/jpeg", b"broken"),
            ],
        ):
            data = products.preview(url)
        self.assertFalse(data["photos"])
        self.assertTrue(data["notice"])
        with patch.object(
            products.time, "monotonic", return_value=time.monotonic() + 601
        ):
            with self.assertRaisesRegex(ValueError, "expired"):
                products.resolve(data["ticket"])


class PageFormats(unittest.TestCase):
    def test_image_formats_and_domains(self):
        cases = [
            (
                "www.myntra.com",
                "Myntra",
                '<meta property="og:image" content="//assets.myntassets.com/s.jpg">',
                "https://assets.myntassets.com/s.jpg",
            ),
            (
                "www.amazon.in",
                "Amazon",
                """<img id="landingImage" data-a-dynamic-image='{"/small.jpg":[300,500],"/large.jpg":[950,1100]}'>""",
                "https://www.amazon.in/large.jpg",
            ),
            (
                "www.flipkart.com",
                "Flipkart",
                '<img alt="Red saree" srcset="/s 320w, /l 1280w">',
                "https://www.flipkart.com/l",
            ),
            (
                "www.meesho.com",
                "Meesho",
                LISTING.decode(),
                "https://images.meeshocdn.com/worn.png",
            ),
            (
                "www.ajio.com",
                "AJIO",
                '<meta name="twitter:image:src" content="/photos/saree.png">',
                "https://www.ajio.com/photos/saree.png",
            ),
            (
                "www.handloom.shop",
                "handloom.shop",
                '<link rel="image_src" href="detail.png">',
                "https://www.handloom.shop/silk/detail.png",
            ),
        ]
        for host, shop, markup, photo in cases:
            with self.subTest(shop=shop):
                url = "https://" + host + "/silk/123"
                self.assertEqual(webfetch.shop_name(url), shop)
                self.assertEqual(products.parse_page(url, markup.encode())[1][0], photo)

    def test_variant_and_login_redirect(self):
        url = "https://weaver.shop/item?variant=20"
        markup = b"""<script type="application/ld+json">
        {"@type":"ProductGroup","name":"Saree","hasVariant":[
            {"@type":"Product","name":"Blue saree","sku":"10","image":"/blue.png"},
            {"@type":"Product","name":"Green saree","sku":"20","image":"/green.png"}
        ]}</script>"""
        info, pics = products.parse_page(url, markup)
        self.assertEqual(info["title"], "Green saree")
        self.assertEqual(pics, ["https://weaver.shop/green.png"])
        with patch.object(
            webfetch,
            "fetch",
            return_value=(
                "https://weaver.shop/login",
                "text/html",
                b"<title>Sign In</title><img class='product' src='/sari.png'>",
            ),
        ) as fetch:
            data = products.preview(url)
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(data["product"]["url"], url)
            self.assertFalse(data["photos"])
            self.assertNotIn("title", data["product"])
            products.forget(data["ticket"])

    def test_public_redirect_and_compressed_page(self):
        start = "https://amzn.in/a"
        dest = "https://www.amazon.in/dp/ABCDE?variant=red"
        redirect = Mock(status=302)
        redirect.getheader.return_value = dest
        item = Mock(status=200)
        item.getheader.side_effect = {
            "Content-Encoding": "gzip",
            "Content-Type": "text/html; charset=UTF-8",
        }.get
        item.read1.side_effect = [gzip.compress(LISTING), b""]
        with patch.object(webfetch, "PublicConnection") as conn:
            conn.return_value.getresponse.side_effect = [redirect, item]
            self.assertEqual(webfetch.fetch(start), (dest, "text/html", LISTING))
            self.assertEqual(conn.return_value.request.call_count, 2)
            self.assertNotIn(
                "Cookie", conn.return_value.request.call_args.kwargs["headers"]
            )

    def test_size_bound_and_public_hosts(self):
        r = Mock()
        r.getheader.return_value = "gzip"
        r.read1.side_effect = [gzip.compress(b"x" * 60000), b""]
        with self.assertRaises(webfetch.Unavailable):
            webfetch.read_limited(r, 1000, time.monotonic() + 1)
        for ip in (
            "127.0.0.1",
            "169.254.169.254",
            "10.0.0.1",
            "::1",
            "fc00::3",
            "::ffff:127.0.0.1",
        ):
            with self.subTest(ip=ip):
                answers = [
                    (socket.AF_INET, 1, 6, "", ("1.1.1.1", 443)),
                    (socket.AF_INET, 1, 6, "", (ip, 443)),
                ]
                with (
                    patch("socket.getaddrinfo", return_value=answers),
                    self.assertRaises(ValueError),
                ):
                    webfetch.public_addresses("www.handloom.shop")
        for invalid in (
            "http://shop.in",
            "https://127.0.0.1",
            "https://a.local",
            "https://user:password@shop.in/",
            "https://shop.in:81/photo",
        ):
            with self.assertRaises(ValueError):
                webfetch.normal_url(invalid)
        self.assertEqual(
            webfetch.shop_name("https://amazon.in.handloom.shop/"),
            "amazon.in.handloom.shop",
        )
