import unittest

import numpy as np

from scripts import head_profile_fit as fit


class OrbitalProfileTests(unittest.TestCase):
    def test_constant_depth_offset_cancels(self):
        depth = np.full((414, 414), 20.0)
        ref = depth / fit.DEPTH_SCALE + 1
        ref[fit.FRONT_CHEEK] += 2 / fit.DEPTH_SCALE
        error = fit.front_residual(ref, depth, np.ones_like(depth, bool))
        np.testing.assert_allclose(error[fit.FRONT_CHEEK], 2)

    def test_missing_anchor_rejected(self):
        depth = np.ones((414, 414))
        mask = np.ones_like(depth, bool)
        mask[220, 236] = False
        with self.assertRaises(ValueError):
            fit.front_residual(depth, depth, mask)

    def test_blink_vertices_locked_on_both_sides(self):
        points = np.array(
            [[0.054, 0.821, 0.060], [-0.054, 0.821, 0.060], [0.045, 0.800, 0.062]]
        )
        np.testing.assert_allclose(fit.lid_protection(points), [1, 1, 0])

    def test_cycle_detects_side_bias(self):
        from unittest.mock import patch

        from scripts import head_cheek_review as review

        front = np.indices((414, 414), dtype=float)[1]
        side = front.copy()

        def camera(slot, views):
            axes = (
                np.eye(3)
                if slot == fit.ear.review.FRONT
                else np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]])
            )
            return np.zeros(3), axes

        with patch.object(fit.ear.review, "camera", camera):
            self.assertAlmostEqual(
                review.cycle_error(front, side, None, slice(100, 145)), 0
            )
            self.assertAlmostEqual(
                review.cycle_error(front, side + 8, None, slice(100, 145)), 8
            )
