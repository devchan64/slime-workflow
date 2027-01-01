import unittest
import numpy as np
from scripts.ear_screen_loss import depth_gradient


class ScreenDepthTest(unittest.TestCase):
    def test_fixed_pixel_on_inclined_surface(self):
        triangle = np.array([[0.0, 0.0, 2.0], [1.0, 0.0, 4.0], [0.0, 1.0, 5.0]])
        shifts = np.array(
            [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0], [1.0, 1.0, 5.0]]
        )
        valid, jac = depth_gradient(triangle[None], shifts[None])
        self.assertTrue(valid[0])
        np.testing.assert_allclose(jac, [[-2.0, -3.0, 1.0, 0.0]])

    def test_skip_tangent_and_degenerate(self):
        triangles = np.array(
            [[[0.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]], np.zeros((3, 3))]
        )
        valid, jac = depth_gradient(triangles, np.zeros((2, 5, 3)))
        self.assertFalse(valid.any())
        self.assertEqual(jac.shape, (0, 5))
        with self.assertRaises(ValueError):
            depth_gradient(triangles, np.full((2, 5, 3), np.nan))
