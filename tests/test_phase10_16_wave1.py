"""Phase 10.16 Wave 1 validation: 13-colour CIEDE2000 pipeline & product variant regression tests."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from studio import colour, products, store, tailor, vton

PALETTE_13 = {
    "red": (190, 28, 36),
    "maroon": (110, 18, 32),
    "black": (20, 20, 22),
    "white": (244, 244, 242),
    "ivory": (242, 234, 212),
    "royal_blue": (28, 56, 168),
    "green": (24, 124, 62),
    "pink": (222, 110, 152),
    "yellow": (232, 194, 42),
    "purple": (116, 44, 146),
    "gold": (212, 175, 55),
    "silver": (192, 196, 202),
}


class Phase1016Wave1Tests(unittest.TestCase):
    def test_thirteen_saree_colours_preserve_ciede2000_in_texture_pipeline(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name, rgb in PALETTE_13.items():
                with self.subTest(colour=name):
                    pdir = root / name
                    pdir.mkdir()
                    crop = Image.new("RGB", (256, 256), rgb)
                    crop.save(pdir / "body.png")
                    doc = {
                        "colour": "#%02x%02x%02x" % rgb,
                        "parts": {
                            "body": {"box": [0, 0, 256, 256]},
                            "border": {"box": None},
                            "pallu": {"box": None},
                        },
                    }
                    tex_bytes = tailor.maps(doc, pdir)["Body"]
                    import io

                    with Image.open(io.BytesIO(tex_bytes)) as tex_im:
                        metrics = colour.compare_images_ciede2000(crop, tex_im)
                    self.assertLess(metrics["mean_delta_e_00"], 0.5, name)

            # Multicoloured fabric check
            pdir = root / "multicoloured"
            pdir.mkdir()
            arr = np.zeros((256, 256, 3), dtype=np.uint8)
            arr[:128, :128] = PALETTE_13["red"]
            arr[:128, 128:] = PALETTE_13["green"]
            arr[128:, :128] = PALETTE_13["royal_blue"]
            arr[128:, 128:] = PALETTE_13["gold"]
            crop = Image.fromarray(arr, "RGB")
            crop.save(pdir / "body.png")
            doc = {
                "colour": "#804040",
                "parts": {
                    "body": {"box": [0, 0, 256, 256]},
                    "border": {"box": None},
                    "pallu": {"box": None},
                },
            }
            import io

            tex_bytes = tailor.maps(doc, pdir)["Body"]
            with Image.open(io.BytesIO(tex_bytes)) as tex_im:
                tile = tex_im.crop((0, 0, tex_im.width, tex_im.width))
                metrics = colour.compare_images_ciede2000(crop, tile)
            self.assertLess(metrics["mean_delta_e_00"], 2.0)

    def test_vton_licences_corrected_to_non_commercial(self):
        st = vton.status()
        by_id = {p["id"]: p for p in st["providers"]}
        for nc in ("catvton", "idm_vton"):
            self.assertIn("CC BY-NC-SA 4.0", by_id[nc]["license"])
            self.assertFalse(by_id[nc]["commercial_permitted"])
        self.assertIn("Apache-2.0", by_id["fashn_vton_1_5"]["license"])
        self.assertFalse(by_id["fashn_vton_1_5"]["commercial_permitted"])

    def test_product_variant_regression_cases(self):
        html = """<html><head><title>Silk Saree</title>
        <script type="application/ld+json">{
          "@type": "ProductGroup",
          "name": "Silk Saree",
          "hasVariant": [
            {"@type": "Product", "sku": "S-RED", "color": "Red", "image": "https://m.media-amazon.com/images/I/red.jpg"},
            {"@type": "Product", "sku": "S-GRN", "color": "Green", "image": "https://m.media-amazon.com/images/I/green.jpg"}
          ]
        }</script></head><body></body></html>"""
        meta = products.Metadata()
        meta.feed(html)
        meta.close()
        info_red, _ = products.base_fields(meta, "https://www.amazon.in/dp/B09ZLLDSDQ?colour=red")
        self.assertEqual(info_red["sku"], "S-RED")
        self.assertEqual(meta.variant_match, "exact")


if __name__ == "__main__":
    unittest.main()
