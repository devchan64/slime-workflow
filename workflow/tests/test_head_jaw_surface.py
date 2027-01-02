import unittest

import numpy as np

from scripts import head_jaw_surface as jaw


class JawSurfaceTest(unittest.TestCase):
    def test_side_and_symmetry(self):
        points = (
            np.array(
                [
                    [45, 300, 220],
                    [-45, 300, 220],
                    [80, 280, 180],
                    [20, 300, 220],
                    [45, 200, 220],
                    [45, 300, 350],
                ]
            )
            / 1000
        )
        camera = np.zeros(3), np.eye(3)[[2, 1, 0]]
        depth = np.full((414, 414), 45.0)
        mask = np.ones_like(depth, bool)
        path = np.asarray(jaw.flow.GUIDE)
        result = jaw.shape(points, camera, depth, mask, path)
        self.assertNotEqual(result[0, 0], points[0, 0])
        self.assertEqual(result[0, 0], -result[1, 0])
        np.testing.assert_array_equal(result[:, 1:], points[:, 1:])
        np.testing.assert_array_equal(result[2:], points[2:])
        with self.assertRaises(ValueError):
            jaw.shape(points, camera, depth, mask, path[::-1])
