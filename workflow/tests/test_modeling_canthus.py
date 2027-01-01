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
