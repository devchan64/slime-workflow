import unittest
import numpy as np
from workflow.domains.modeling_studio import replay_brow_center, replay_review


class BrowCenterTests(unittest.TestCase):
    def test_midline_and_outer_skin_stay_fixed(self):
        points = (
            np.array(
                [[x, 830, 84] for x in (0, 3, -3, 9, -10)]
                + [[4, 810, 84], [4, 830, 70]],
                dtype=float,
            )
            / 1000
        )
        original = points.copy()
        result = replay_brow_center.shape(points)
        np.testing.assert_array_equal(points, original)
        np.testing.assert_array_equal(result[:, :2], points[:, :2])
        np.testing.assert_array_equal(result[[0, 3, 4, 5, 6]], points[[0, 3, 4, 5, 6]])
        self.assertGreater(result[1, 2], points[1, 2])
        self.assertEqual(result[1, 2], result[2, 2])

    def test_replay_requires_registered_source(self):
        self.assertIn("browCenter", replay_review.REVIEW_STAGES)
        self.assertIs(
            replay_review.RECIPES["browCenter"][0], replay_brow_center.from_reviews
        )

    def test_blend_fills_both_sides_and_preserves_bridge(self):
        points = (
            np.array(
                [[x, 829, 83] for x in (0, -6, 6, 20)] + [[6, 850, 86]], dtype=float
            )
            / 1000
        )
        candidate = replay_brow_center.blend(points)
        np.testing.assert_array_equal(candidate[[0, 3]], points[[0, 3]])
        np.testing.assert_array_equal(candidate[:, :2], points[:, :2])
        self.assertEqual(candidate[1, 2], candidate[2, 2])
        self.assertGreater(candidate[1, 2], points[1, 2])
        self.assertLess(candidate[4, 2], points[4, 2])
        self.assertIs(
            replay_review.RECIPES["browBlend"][0], replay_brow_center.blend_from_reviews
        )

    def test_joint_fit_is_symmetric_and_strength_is_linear(self):
        points = np.array([[x, 830, 83] for x in (0, -6, 6, 21)], dtype=float) / 1000
        full = replay_brow_center.fit_sections(points)
        half = replay_brow_center.fit_sections(points, strength=0.5)
        np.testing.assert_array_equal(full[[0, 3]], points[[0, 3]])
        np.testing.assert_array_equal(full[:, :2], points[:, :2])
        np.testing.assert_allclose(half, (points + full) / 2)
        self.assertEqual(full[1, 2], full[2, 2])
        self.assertGreater(full[1, 2], points[1, 2])
        self.assertIs(
            replay_review.RECIPES["browFit"][0], replay_brow_center.fit_from_reviews
        )
        with self.assertRaises(ValueError):
            replay_brow_center.fit_from_reviews(None, strength=float("nan"))
