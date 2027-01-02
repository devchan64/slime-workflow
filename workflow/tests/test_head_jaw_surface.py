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

    def test_balance_moves_volume_without_moving_ear(self):
        camera = np.zeros(3), np.eye(3)[[2, 1, 0]]
        p = np.array([[45, 285, 195], [45, 285, 244], [82, 285, 195]]) / 1000
        p = np.vstack([p, p * [-1, 1, 1]])
        depth = np.full((414, 414), 45.0)
        depth[:, 195] = 50
        q = jaw.balance_width(p, camera, depth, 1)
        self.assertLess(q[0, 0], p[0, 0])
        self.assertGreater(q[1, 0], p[1, 0])
        np.testing.assert_array_equal(q[2], p[2])
        np.testing.assert_array_equal(q[:3] * [-1, 1, 1], q[3:])
        with self.assertRaises(ValueError):
            jaw.balance_width(p, camera, depth, 2)

    def test_throat_requires_symmetric_surface(self):
        with self.assertRaises(ValueError):
            jaw.soften_throat(
                np.array(
                    [[0.02, 0.73, 0.03], [0.021, 0.73, 0.03], [0.02, 0.731, 0.03]]
                ),
                np.array([[0, 1, 2]]),
            )

    def test_cheek_symmetry_and_protection(self):
        p = (
            np.array([[60, 255, 242], [-60, 255, 242], [30, 255, 242], [60, 300, 242]])
            / 1000
        )
        camera = np.zeros(3), np.eye(3)[[2, 1, 0]]
        depth = np.full((414, 414), 60.0)
        q = jaw.blend_cheek(p, camera, depth, 2.4)
        self.assertAlmostEqual(q[0, 0], 0.0624)
        self.assertAlmostEqual(q[0, 0], -q[1, 0])
        np.testing.assert_array_equal(p[2:], q[2:])
        with self.assertRaises(ValueError):
            jaw.blend_cheek(p, camera, depth, 4)
