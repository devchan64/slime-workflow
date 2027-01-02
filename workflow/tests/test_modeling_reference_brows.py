import unittest

import numpy as np

from scripts import head_reference_brows as brows


class BrowPigmentTest(unittest.TestCase):
    def test_only_front_brow_band_is_colored(self):
        rgb = (
            brows.pigment(
                np.array([140, 140, 140, 205]),
                np.array([148, 148, 200, 148]),
                np.array([70, -70, 70, 70]),
            )
            * 255
        )
        np.testing.assert_allclose(rgb[1:], np.tile(brows.review.SKIN, (3, 1)))
        self.assertTrue((rgb[0] < brows.review.SKIN).all())

    def test_wrong_topology_rejected(self):
        with self.assertRaises(ValueError):
            brows.build(b"", [])
