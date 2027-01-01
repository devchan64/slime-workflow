import unittest

import numpy as np

from scripts import head_oblique_review as review


class ObliqueReviewTests(unittest.TestCase):
    def test_both_directions_and_occlusion(self):
        target = np.zeros((350, 100), bool)
        target[:, 10:90] = True
        mask = target.copy()
        mask[:, 10:13] = False
        mask[:, 87:90] = False
        depth = np.full(mask.shape, 40.0)
        depth[215] = 0
        for sign in (-1, 1):
            axes = np.eye(3)
            axes[0, 2] = sign * 0.25
            stats = review.compare(target, [(depth, mask)], np.array([50, 0, 0]), axes)
            self.assertEqual(stats["cheek"]["matched"], 38)
            self.assertEqual(stats["jaw"]["matched"], 58)
            self.assertEqual(stats["cheek"]["signedPx"], [-3])

    def test_missing_edge(self):
        with self.assertRaises(ValueError):
            review.edge(np.zeros((3, 4), bool), np.arange(3), 1)

    def test_bend_ignores_depth_offset_and_detects_ridge(self):
        flat = np.full((414, 414), 60.0)
        visible = np.ones_like(flat, bool)
        ridge = flat.copy()
        ridge[228:233] += 1
        self.assertAlmostEqual(review.vertical_bend(flat, visible), 0)
        self.assertGreater(review.vertical_bend(ridge, visible), 0)
        self.assertAlmostEqual(
            review.vertical_bend(ridge, visible),
            review.vertical_bend(ridge + 40, visible),
        )
        visible[229, 275] = False
        with self.assertRaises(ValueError):
            review.vertical_bend(flat, visible)

    def test_arch_holds_lids_and_ear_and_preserves_symmetry(self):
        from scripts import head_profile_fit as fit

        points = (
            np.array(
                [[54, 821, 60], [80, 807, -10], [55, 804, 54], [-55, 804, 54]], float
            )
            / 1000
        )
        q = fit.arch(points, 3)
        np.testing.assert_array_equal(q[:2], points[:2])
        np.testing.assert_allclose(q[2] * [-1, 1, 1], q[3])
        self.assertGreater(q[2, 0], points[2, 0])
