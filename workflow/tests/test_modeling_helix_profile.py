import unittest

import numpy as np

from scripts.ear_profile_loss import ProfileLoss
from workflow.domains.modeling_studio import helix_profile as tool
from workflow.domains.modeling_studio import replay_review


class ProfileTest(unittest.TestCase):
    def test_gradient_and_occlusion(self):
        objective = ProfileLoss()
        x = objective.target.copy()
        x[30:33] += 4
        cost, gradient = objective.evaluate(x)
        self.assertGreater(cost, objective.evaluate(objective.target)[0])
        for idx in (0, 14, 22, 30, 32, 48, 64):
            step = np.eye(len(x))[idx] * 1e-5
            delta = objective.evaluate(x + step)[0] - objective.evaluate(x - step)[0]
            self.assertAlmostEqual(delta / 2e-5, gradient[idx], places=6)
        x[20] = np.nan
        with self.assertRaises(ValueError):
            objective.evaluate(x)

    def test_controls(self):
        self.assertIs(replay_review.RECIPES[tool.STAGE][0], tool.from_reviews)
        self.assertEqual(len(tool.ANCHORS), len(tool.COEFFICIENTS))
        for value in (True, -1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                tool.shape(None, None, None, value)
