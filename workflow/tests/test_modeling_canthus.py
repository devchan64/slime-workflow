import unittest

import numpy as np

from workflow.domains.modeling_studio import replay_canthus, replay_review


class CanthusTest(unittest.TestCase):
    def test_fixed_topology_requires_original_review(self):
        self.assertIn("canthus", replay_review.REVIEW_STAGES)
        self.assertIs(replay_review.RECIPES["canthus"][0], replay_canthus.from_reviews)
        with self.assertRaisesRegex(ValueError, "r27.62"):
            replay_canthus.build(b"wrong source")

    def test_inner_corner_is_symmetric_and_depth_limited(self):
        points = (
            np.array(
                [
                    [20, 828, 68],
                    [56, 830, 55],
                    [0, 830, 83],
                    [20, 828, 50],
                    [20, 828, 81],
                ]
            )
            / 1000
        )
        original = points.copy()
        mirror = np.array([-1, 1, 1])
        outer, inner = replay_canthus.displacements(points)
        outer_other, inner_other = replay_canthus.displacements(points * mirror)
        np.testing.assert_array_equal(original, points)
        np.testing.assert_allclose(outer, -outer_other)
        np.testing.assert_allclose(inner * mirror, inner_other)
        np.testing.assert_allclose(inner[0] * 1000, [0.65, 0, -0.45])
        np.testing.assert_array_equal(inner[1:], 0)
        self.assertAlmostEqual(outer[1] * 1000, -0.4)
        self.assertEqual(outer[2], 0)


class CornerBandsTest(unittest.TestCase):
    def test_mirrored_masks_keep_upper_lower_and_extension_separate(self):
        from scripts.head_canthus_projection import corner_bands

        target = np.zeros((10, 16), bool)
        target[2:8, 1:12] = True
        actual = target.copy()
        actual[1, 11:13] = True
        actual[7, 10:12] = False
        result = corner_bands(target, actual, 2)
        self.assertEqual(result, corner_bands(target[:, ::-1], actual[:, ::-1], 3))
        self.assertEqual(result["upper"]["excess"], 1 / 16)
        self.assertEqual(result["lower"]["missing"], 2 / 16)
        self.assertEqual(result["pastTip"]["excess"], 1 / 16)
        with self.assertRaises(ValueError):
            corner_bands(target, actual[:-1], 2)


class InnerDepthTests(unittest.TestCase):
    def test_symmetric_recess_preserves_base_and_back(self):
        from scripts.head_inner_depth import corner, recess

        points = np.zeros((corner.arc.LID_END + 1, 3))
        lids = corner.rim(points)
        lids[0, :, :, 0] = 0.021
        lids[1, :, :, 0] = -0.021
        lids[:, :, :, 1] = 0.829
        result = recess(points, 0.5)
        moved = corner.rim(result)
        np.testing.assert_array_equal(points[:, :2], result[:, :2])
        np.testing.assert_array_equal(moved[:, [0, -1]], lids[:, [0, -1]])
        np.testing.assert_array_equal(moved[0, :, :, 2], moved[1, :, :, 2])
        self.assertAlmostEqual(moved[:, :, :, 2].min(), -0.0005)
        self.assertEqual(points[:, 2].min(), 0)
        for depth in (0, -0.1, 0.51, np.nan):
            with self.assertRaises(ValueError):
                recess(points, depth)


class CornerConsistencyTests(unittest.TestCase):
    def test_opposing_or_flat_change_is_not_a_joint_gain(self):
        from scripts.head_corner_consistency import direction

        before = [0.88, 0.89]
        mixed = direction(before, [0.9, 0.87])
        self.assertTrue(mixed["opposite"])
        self.assertFalse(mixed["bothImproved"])
        self.assertAlmostEqual(mixed["independentDeltaPp"], -2)
        flat = direction(before, [0.9, 0.89])
        self.assertFalse(flat["opposite"])
        self.assertFalse(flat["sameDirection"])
        self.assertFalse(flat["bothImproved"])
        self.assertTrue(direction(before, [0.90, 0.91])["bothImproved"])
        with self.assertRaises(ValueError):
            direction(before, [0.90, np.nan])
