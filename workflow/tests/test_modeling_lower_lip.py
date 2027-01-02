import unittest

import numpy as np

from scripts.head_lower_lip import CENTER, RINGS, curve


class LowerLipTests(unittest.TestCase):
    def test_only_lower_surface_changes(self):
        grid = np.arange((RINGS + 2) * 14).reshape(-1, 14)
        p = np.zeros((grid.size, 3))
        p[grid, 0] = np.tile(np.arange(-3, 4), 2) * 0.001
        p[grid[:, :7], 1] = (CENTER - 2) * 0.001
        p[grid[:, 7:], 1] = (CENTER + 2) * 0.001
        p[grid[:, 3], 1] -= 0.001
        q = curve(p, grid, 3.5)
        self.assertGreater(q[grid[4, 3], 1], p[grid[4, 3], 1])
        np.testing.assert_array_equal(q[grid[RINGS - 1 :]], p[grid[RINGS - 1 :]])
        np.testing.assert_array_equal(q[grid[:, 7:]], p[grid[:, 7:]])
        np.testing.assert_allclose(q[grid[:, :7], 1], q[grid[:, 6::-1], 1])

    def test_invalid_width(self):
        for width in [0, float("nan"), 6]:
            with self.assertRaises(ValueError):
                curve(None, None, width)
