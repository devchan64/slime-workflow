import unittest

import numpy as np
from scipy.spatial import Delaunay

from scripts.head_chin_polish import polish


class ChinTests(unittest.TestCase):
    def test_symmetric_bump_and_locked_rows(self):
        x, y = np.meshgrid(np.arange(-10, 11, 2), np.arange(736, 770, 2))
        points = np.column_stack([x.ravel(), y.ravel(), np.full(x.size, 78.0)]) / 1000
        points[(x.ravel() == 0) & (y.ravel() == 746), 2] += 0.0003
        faces = Delaunay(points[:, :2]).simplices
        q = polish(points, faces, 12)
        self.assertLess(q[:, 2].max(), points[:, 2].max())
        np.testing.assert_allclose(
            q.reshape(*x.shape, 3)[:, ::-1], q.reshape(*x.shape, 3) * [-1, 1, 1]
        )
        np.testing.assert_array_equal(
            q[points[:, 1] > 0.765], points[points[:, 1] > 0.765]
        )
        with self.assertRaises(ValueError):
            points[0, 0] += 0.0001
            polish(points, faces, 12)

    def test_invalid_radius(self):
        for invalid in (0, 19, float("nan")):
            with self.assertRaises(ValueError):
                polish(None, None, invalid)
