"""Phase 10.23 tests: Mode C neutral model reference & Mode D framing validation."""

import unittest

from PIL import Image

from studio import store, vton


class Phase1023Tests(unittest.TestCase):
    def test_neutral_model_photo_is_valid_full_body(self):
        p = vton.neutral_model_photo()
        self.assertIsNotNone(p)
        self.assertTrue(p.is_file())
        with Image.open(p) as im:
            res = vton.validate_person_photo(im)
        self.assertTrue(res["valid"])

    def test_validate_person_photo_rejects_face_only_blurry_and_dark(self):
        portrait = store.ROOT / "samples" / "Portrait.png"
        with Image.open(portrait) as im:
            with self.assertRaises(ValueError) as ctx:
                vton.validate_person_photo(im)
            self.assertIn("full-body", str(ctx.exception).lower())

        # Too dark
        with self.assertRaises(ValueError):
            vton.validate_person_photo(Image.new("RGB", (600, 900), (10, 10, 10)))

        # Landscape
        with self.assertRaises(ValueError):
            vton.validate_person_photo(Image.new("RGB", (900, 600), (180, 180, 180)))


if __name__ == "__main__":
    unittest.main()
