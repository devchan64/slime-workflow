import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import review_modeling_blind as blind


class DetailPanelTests(unittest.TestCase):
    def test_magnification_keeps_same_pixels_and_order(self):
        size = blind.head_sheet.SIZE
        row = np.tile(np.arange(size * 3, dtype=np.uint16) % 251, (size, 1)).astype(
            np.uint8
        )
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for slot in range(8):
                for kind in ("mono", "color"):
                    Image.fromarray(row).save(folder / f"{kind}-{slot}.png")
            panels = dict(blind.detail_panels(folder))
            self.assertEqual(len(panels), 2 * len(blind.DETAILS))
            for name, (_, left, top, right, bottom) in blind.DETAILS.items():
                expected = np.hstack(
                    [column[top:bottom, left:right] for column in np.hsplit(row, 3)]
                )
                np.testing.assert_array_equal(
                    np.asarray(panels[f"detail-{name}-mono.png"]),
                    expected.repeat(2, 0).repeat(2, 1),
                )
            Image.new("RGB", (size * 2, size)).save(folder / "mono-0.png")
            with self.assertRaises(ValueError):
                list(blind.detail_panels(folder))
