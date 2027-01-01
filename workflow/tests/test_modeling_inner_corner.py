import unittest
import numpy as np
from workflow.domains.modeling_studio import inner_corner as corner, replay_review


class InnerCornerTests(unittest.TestCase):
    def test_basis_mirrors_only_x_and_keeps_bridge_and_outer_corner(self):
        points = (
            np.array([[20, 826, 69], [-20, 826, 69], [12, 830, 68], [53, 833, 61]])
            / 1000
        )
        delta = corner.basis(points, None) @ np.ones(27)
        self.assertGreater(delta[0, 0], 0)
        np.testing.assert_array_equal(delta[0] * [-1, 1, 1], delta[1])
        np.testing.assert_array_equal(delta[2:], 0)

    def test_rejects_partial_views_and_wrong_input(self):
        with self.assertRaises(ValueError):
            corner.solve([(np.eye(3), np.ones(3))] * 5)
        with self.assertRaises(ValueError):
            corner.apply_generated(b"wrong", b"wrong", 1)
        with self.assertRaisesRegex(ValueError, "앞머리"):
            replay_review.run(None, dict(stage="facialDetail", innerCornerStrength=0.4))

    def test_all_local_tools_have_registered_recipes(self):
        for stage in replay_review.LOCAL_STAGES:
            self.assertIn(stage, replay_review.REVIEW_STAGES)
            self.assertIn(stage, replay_review.RECIPES)
