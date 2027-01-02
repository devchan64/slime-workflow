import unittest

import numpy as np

from scripts.head_blink_lashes import lower_tips


class BlinkLashTests(unittest.TestCase):
    def test_roots_and_thickness_stay_fixed(self):
        p = np.arange(5 * 12 * 3, dtype=float).reshape(-1, 3) / 1000
        q = lower_tips(p, 3.4)
        np.testing.assert_array_equal(p[::12], q[::12])
        np.testing.assert_array_equal(p[11::12], q[11::12])
        delta = (q - p).reshape(-1, 12, 3)
        np.testing.assert_allclose(delta, delta[:, ::-1], atol=1e-14)
        np.testing.assert_allclose(delta[2, 5], [0, -0.0034, 0])
        np.testing.assert_array_equal(lower_tips(p, 0), p)

    def test_invalid_strip_and_drop(self):
        for count, drop in [(13, 1), (12, 5), (12, float("nan"))]:
            with self.assertRaises(ValueError):
                lower_tips(np.zeros((count, 3)), drop)

    def test_bow_leaves_root_tip_and_outer_corner(self):
        p = np.zeros((50 * 12, 3))
        q = lower_tips(p, 0, 1.5).reshape(50, 12, 3)
        np.testing.assert_array_equal(q[:, [0, 5, 6, 11]], 0)
        np.testing.assert_array_equal(q[-3:], 0)
        self.assertLess(q[25, 2, 1], -0.001)
        with self.assertRaises(ValueError):
            lower_tips(p, 0, float("nan"))

    def test_intermediate_collision_fails(self):
        from unittest.mock import patch

        from scripts import head_blink_lashes as lashes

        p = np.zeros((12, 3))
        with (
            patch.object(
                lashes.topology,
                "self_intersections",
                side_effect=[{"count": 0}] * 43 + [{"count": 1}],
            ),
            self.assertRaisesRegex(ValueError, "43%"),
        ):
            lashes.verify_strip(p, p, None)
