"""Provider registry and seller metadata extraction tests (offline)."""

import unittest

from studio import products, providers, webfetch

RICH_PAGE = b"""
<html><head><title>Crimson Kanjivaram</title>
<meta property="og:title" content="Crimson Kanjivaram Saree">
<meta property="product:original_price:amount" content="8999">
<script type="application/ld+json">
{"@type":"Product", "name":"Crimson Kanjivaram Saree", "brand":{"name":"Weaver"},
 "color":"Crimson", "material":"Silk", "sku":"KV01", "image":["/main.jpg"],
 "offers":{"price":5999, "priceCurrency":"INR", "availability":"https://schema.org/InStock"},
 "aggregateRating":{"ratingValue":"4.3", "reviewCount":"128"},
 "additionalProperty":[
   {"name":"Saree Length","value":"6.3 m"},
   {"name":"Saree Width","value":"1.12 m"},
   {"name":"Blouse","value":"0.8 m matching blouse piece included"},
   {"name":"Occasion","value":"Wedding"}],
 "hasVariant":[
   {"@type":"Product","name":"Crimson Kanjivaram Saree","sku":"KV01","color":"Crimson","image":"/main.jpg"},
   {"@type":"Product","name":"Emerald Kanjivaram Saree","sku":"KV02","color":"Emerald","image":"/emerald.jpg"}]}
</script></head><body>
<img class="product-gallery" src="/main.jpg">
</body></html>
"""


class Providers(unittest.TestCase):
    def test_registry_maps_known_and_unknown_stores(self):
        for url, name in [
            ("https://www.myntra.com/saree/1", "Myntra"),
            ("https://www.amazon.in/dp/ABC", "Amazon"),
            ("https://www.flipkart.com/saree/p/itm", "Flipkart"),
            ("https://www.tatacliq.com/saree/p/1", "Tata CLiQ"),
            ("https://www.nykaafashion.com/saree/p/1", "Nykaa Fashion"),
            ("https://www.nalli.com/saree", "Nalli"),
            ("https://www.kalyansilks.com/saree", "Kalyan Silks"),
            ("https://www.pothys.com/saree", "Pothys"),
        ]:
            with self.subTest(url=url):
                self.assertEqual(providers.provider_for(url).name, name)
                self.assertEqual(webfetch.shop_name(url), name)
        self.assertEqual(providers.provider_for("https://weaver.example.org/x").name, "Generic")

    def test_metadata_enrichment_uses_only_store_facts(self):
        url = "https://www.myntra.com/saree/1?pid=KV01"
        info, candidates, details = providers.parse_with_details(url, RICH_PAGE)
        self.assertEqual(info["price"], "5999")
        self.assertEqual(info["price_value"], 5999.0)
        self.assertEqual(info["mrp"], 8999.0)
        self.assertEqual(info["discount_percent"], 33)
        self.assertEqual(info["rating"], 4.3)
        self.assertEqual(info["review_count"], 128)
        self.assertEqual(info["availability"], "InStock")
        self.assertEqual(info["saree_length_m"], 6.3)
        self.assertEqual(info["saree_width_m"], 1.12)
        self.assertIn("matching blouse piece", info["blouse"])
        self.assertEqual(info["occasion"], "Wedding")
        self.assertEqual(info["colours"], ["Crimson", "Emerald"])
        self.assertEqual(len(info["variants"]), 2)
        self.assertEqual(info["metadata_source"], "Seller / public product page")
        self.assertEqual(candidates[0], "https://www.myntra.com/main.jpg")
        self.assertIn("mrp", details)
        self.assertEqual(products.parse_page(url, RICH_PAGE)[0], info)

    def test_preview_exposes_details_without_changing_base_product(self):
        import io
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from fastapi.testclient import TestClient
        from studio import store
        from studio.app import app

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(patch.object(store, "DATA", Path(tmp.name)))
        self.enterContext(patch.object(products, "_previews", {}))
        raw = (store.ROOT / "samples" / store.SAMPLES["flat"]).read_bytes()
        client = TestClient(app)
        self.addCleanup(client.close)
        url = "https://www.myntra.com/saree/1?pid=KV01"
        with patch.object(
            webfetch,
            "fetch",
            side_effect=[(url, "text/html", RICH_PAGE), (url, "image/jpeg", raw)],
        ):
            data = client.post("/api/links/preview", json={"url": url}).json()
        self.assertEqual(data["product"]["title"], "Crimson Kanjivaram Saree")
        self.assertNotIn("mrp", data["product"])
        self.assertEqual(data["details"]["mrp"], 8999.0)
        self.assertEqual(data["details"]["discount_percent"], 33)
        self.assertEqual(len(data["photos"]), 1)
        r = client.post(
            "/api/import",
            json={"ticket": data["ticket"], "index": 0, "layout": "flat"},
        )
        self.assertEqual(r.status_code, 200, r.text[:150])
        self.assertEqual(r.json()["product"]["mrp"], 8999.0)
        self.assertEqual(r.json()["product"]["metadata_source"], "Seller / public product page")

    def test_compatibility_report_marks_live_status_honestly(self):
        rows = providers.compatibility_report({})
        self.assertGreaterEqual(len(rows), 10)
        self.assertTrue(all(row["live_tested"] is False for row in rows))
        self.assertEqual(rows[0]["store"], "Myntra")

    def test_compatibility_report_loads_persisted_live_checks(self):
        import json
        import tempfile
        from pathlib import Path
        from unittest.mock import patch

        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        saved = Path(tmp.name) / "results.json"
        saved.write_text(
            json.dumps(
                {
                    "Amazon": [
                        {
                            "url": "https://www.amazon.in/dp/ABC",
                            "status": "ok",
                            "photos": 5,
                        }
                    ]
                }
            ),
            encoding="utf8",
        )
        with patch.object(providers, "RESULTS_FILE", saved):
            rows = providers.compatibility_report()
        amazon = next(r for r in rows if r["store"] == "Amazon")
        myntra = next(r for r in rows if r["store"] == "Myntra")
        self.assertTrue(amazon["live_tested"])
        self.assertEqual(amazon["support"], "tested (working)")
        self.assertFalse(myntra["live_tested"])
        self.assertEqual(myntra["support"], "generic (live unverified)")


if __name__ == "__main__":
    unittest.main()
