import unittest

import numpy as np

from scripts import head_jaw_profile as profile


class JawProfileTest(unittest.TestCase):
    def setUp(self):
        y, x = np.indices((414, 414), dtype=float)
        self.depth = x + y
        self.archive = {
            "coords": np.array([y, x]),
            "common": np.ones_like(x, bool),
            "mesh": self.depth,
            "reference": self.depth * 2,
        }
        self.basis = np.array(list(profile.brushes(self.archive["coords"])))

    def test_same_relative_gradient_no_change(self):
        h = profile.fit_heights(self.archive, self.depth, self.basis, 2)
        np.testing.assert_allclose(h, 0, atol=1e-8)
        self.assertTrue(np.all(self.basis[:, :261] == 0))

    def test_bounded_and_invalid(self):
        self.archive["reference"] = self.depth + self.basis[2] * 20
        h = profile.fit_heights(self.archive, self.depth, self.basis, 1)
        self.assertGreater(h[2], 0)
        self.assertLessEqual(abs(h).max(), 1)
        with self.assertRaises(ValueError):
            profile.fit_heights(self.archive, self.depth, self.basis, 0)
