import unittest

import numpy as np

from scripts import head_globe_radius as globe


class GlobeTests(unittest.TestCase):
    def test_spherical_with_fixed_iris(self):
        angle = np.linspace(0, np.pi, 101)
        offset = 19 * np.column_stack(
            [np.sin(angle), np.zeros_like(angle), np.cos(angle)]
        )
        points = (globe.CENTER + offset) / 1000
        result = globe.expand(points, 0.8, 0.65, 0.8)
        moved = result * 1000 - (globe.CENTER - [0.8, 0, 0.65])
        np.testing.assert_allclose(np.linalg.norm(moved, axis=1), 19.8)
        iris = (offset[:, 0] < 11) & (offset[:, 2] > 0)
        np.testing.assert_allclose(moved[iris, :2], offset[iris, :2], atol=1e-10)
        mirror = np.array([-1, 1, 1])
        np.testing.assert_allclose(
            result * mirror, globe.expand(points * mirror, 0.8, 0.65, 0.8)
        )

    def test_socket_clearance_and_far_lock(self):
        center = (globe.CENTER - [0.8, 0, 0.65]) / 1000
        p = center + np.array([[0, 0, 0.019], [0, 0.05, 0]])
        q = globe.socket(p, 0.8, 0.65, 0.8)
        self.assertGreater(np.linalg.norm(q[0] - center), 0.0198)
        np.testing.assert_array_equal(q[1], p[1])

    def test_invalid_source(self):
        with self.assertRaises(ValueError):
            globe.build(b"wrong", 0.8, 0.65, 0.8)
