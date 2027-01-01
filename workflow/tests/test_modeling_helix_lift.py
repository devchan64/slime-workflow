import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import helix_lift as lift, replay_review


class LiftTest(unittest.TestCase):
    def test_recipe_and_strength(self):
        self.assertIs(replay_review.RECIPES[lift.STAGE][0], lift.from_reviews)
        for value in (False, float("nan"), -0.1, 1.1):
            with self.assertRaises(ValueError):
                lift.shape(None, None, None, value)
        points = np.zeros((2, 3))
        result = lift.shape(points, None, None, 0)
        self.assertFalse(np.shares_memory(points, result))
        np.testing.assert_array_equal(points, result)

    def test_depth_change_protects_mirror_without_freezing_distant_points(self):
        base = np.array([[0.08, 0.0, 0.0], [-0.08, 0.0, 0.0], [0.10, 0.0, 0.0]])
        proposed = base + [0.0, 0.001, 0.0]

        def frame(depth):
            return (
                np.array([[depth]]),
                np.ones((1, 1), bool),
                np.array([[0, 1, 2]]),
                np.array([[1.0, 0.0, 0.0]]),
            )

        with patch.object(
            lift.depth_contours, "rasterize", side_effect=[frame(1), frame(2)] * 2
        ):
            result = lift.shield(base, proposed, None, lift.FRONT, None)
            np.testing.assert_array_equal(result[:2], base[:2])
            np.testing.assert_array_equal(result[2], proposed[2])
            np.testing.assert_array_equal(
                lift.shield(base, proposed, None, lift.BACK, None), proposed
            )
