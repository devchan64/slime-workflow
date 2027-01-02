import unittest

import numpy as np

from scripts import head_lip_volume as lip
from scripts import head_material_review as review


class LipVolumeTests(unittest.TestCase):
    def test_projected_pixel_centres(self):
        xy = np.array([[4.0, 9.0], [5.0, 10.0]])
        np.testing.assert_allclose(
            review.zoom_pixels(xy, 4, 9, 4), [[1.5, 1.5], [5.5, 5.5]]
        )
        np.testing.assert_array_equal(review.zoom_pixels(xy, 0, 0, 1), xy)
        with self.assertRaises(ValueError):
            review.zoom_pixels(xy, 0, 0, 0)

    def test_seam_and_oral_wall_unchanged(self):
        grid = np.arange(4 * (lip.RINGS + 3)).reshape(-1, 4)
        p = np.tile(
            [
                [-0.004, 0.774, 0.087],
                [0.004, 0.774, 0.087],
                [-0.004, 0.762, 0.087],
                [0.004, 0.762, 0.087],
            ],
            (len(grid), 1),
        )
        base = np.full_like(p, 0.5)
        q, tint = lip.contour(p, base, grid, 0.55)
        color = lip.soften(base, grid, p)
        fixed = grid[[0, *range(lip.RINGS - 1, len(grid))]]
        np.testing.assert_array_equal(q[fixed], p[fixed])
        for c in [color, tint]:
            np.testing.assert_array_equal(c[fixed], base[fixed])
            np.testing.assert_array_equal(c[::2], c[1::2])
            self.assertTrue(np.any(c != base))
        self.assertGreater(q[grid[5, 2], 2], p[grid[5, 2], 2])
        with self.assertRaises(ValueError):
            lip.contour(p, base, grid, -1)
