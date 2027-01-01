import unittest

import numpy as np

from workflow.domains.modeling_studio import ear_balance as tool
from workflow.domains.modeling_studio import replay_review


class EarBalanceTests(unittest.TestCase):
    def test_separate_fields(self):
        half = np.array([[72, 813, -12], [78, 822, -22], [71, 741, 23]]) / 1000
        points = np.vstack((half, half * [-1, 1, 1]))
        root = tool.reshape(points, 1, 0)
        ridge = tool.reshape(points, 0, 1)
        both = tool.reshape(points, 1, 1)
        np.testing.assert_allclose(root + ridge - points, both)
        np.testing.assert_array_equal(both[:, 1:], points[:, 1:])
        np.testing.assert_array_equal(both[2], points[2])
        np.testing.assert_allclose(both[:3] * [-1, 1, 1], both[3:])
        self.assertGreater(
            abs(root[0, 0] - points[0, 0]), abs(ridge[0, 0] - points[0, 0])
        )
        self.assertGreater(
            abs(ridge[1, 0] - points[1, 0]), abs(root[1, 0] - points[1, 0])
        )

    def test_bounds(self):
        self.assertIn(tool.STAGE, replay_review.REVIEW_STAGES)
        for bad in (True, -1, 1.1, float("nan")):
            for args in [(bad, 0), (0, bad)]:
                with self.assertRaises(ValueError):
                    tool.reshape(None, *args)

    def test_profile_objective_gradient(self):
        from scripts.fit_ear_profile import objective

        values = np.array([0.4, -0.7])
        groups = [(np.array([1.0, -2.0]), np.array([[0.1, 0.2], [0.7, 1.0]]))]
        _, gradient = objective(values, groups)
        h = 1e-6
        numeric = [
            (
                objective(values + h * v, groups)[0]
                - objective(values - h * v, groups)[0]
            )
            / (2 * h)
            for v in np.eye(2)
        ]
        np.testing.assert_allclose(gradient, numeric, atol=1e-6)
        self.assertIs(replay_review.RECIPES[tool.PROFILE_STAGE][0], tool.from_profile)

    def test_depth_target_is_ceiling(self):
        from scripts.fit_ear_profile import target_objective

        prior = np.zeros(2)
        for value in (0.3, 1.5):
            groups = [(np.array([value]), np.array([[1.0, 0.0]]))]
            cost, gradient = target_objective(prior, groups, prior, tool.DEPTH_TARGET)
            if value < 1:
                self.assertEqual(cost, 0)
                np.testing.assert_array_equal(gradient, 0)
            else:
                self.assertGreater(cost, 0)
                self.assertGreater(gradient[0], 0)
        self.assertIs(replay_review.RECIPES[tool.TARGET_STAGE][0], tool.from_target)

    def test_track_recipe(self):
        self.assertIs(replay_review.RECIPES[tool.TRACK_STAGE][0], tool.from_tracks)
        self.assertEqual(np.shape(tool.TRACK_GRID), (3, 5, 5))
