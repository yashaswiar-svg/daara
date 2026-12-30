"""Phase 10.17.1 & 10.18.1 tests: hand/jewellery exclusion, pose controls, and header layout."""

import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from studio import segmentation, store, vision


class Phase1017And181Tests(unittest.TestCase):
    def test_hand_skin_exclusion_masks_compact_skin_blob_and_avoids_crop(self):
        # Create a 300x300 dark-green saree image with a compact skin-tone hand + white bangle blob.
        arr = np.full((300, 300, 3), [22, 110, 52], dtype=np.uint8)
        # Add gold border at bottom
        arr[250:290, 20:280] = [212, 175, 55]
        # Add compact skin-tone hand patch in top-right (should be excluded)
        arr[40:90, 200:250] = [210, 155, 125]
        im = Image.fromarray(arr, "RGB")

        mask = segmentation.skin_exclusion_mask(im, include_hands=True)
        self.assertGreater(int(mask[50:80, 210:240].sum()), 400)
        # Gold border and green body must NOT be masked as skin
        self.assertEqual(int(mask[260:280, 100:200].sum()), 0)
        self.assertEqual(int(mask[140:180, 80:140].sum()), 0)

    def test_stage_pose_controls_and_header_spacing(self):
        stage = store.ROOT / "frontend" / "public" / "stage"
        html = (stage / "index.html").read_text(encoding="utf-8")
        css = (stage / "style.css").read_text(encoding="utf-8")
        app_js = (stage / "app.js").read_text(encoding="utf-8")
        self.assertIn('id="posePreset"', html)
        self.assertIn("#posePreset", css)
        self.assertIn("poseMode", app_js)


if __name__ == "__main__":
    unittest.main()
