import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import helix_balance as tool
from workflow.domains.modeling_studio import replay_review


class HelixBalanceTest(unittest.TestCase):
    def test_strength_and_symmetry(self):
        points = np.array(
            [[-0.084, 0.824, -0.033], [0.084, 0.824, -0.033], [0, 0.82, -0.03]]
        )
        shift = (np.array([0]), np.array([1]), np.array([5.0]))
        with patch.object(
            tool.helix_posterior, "prepare_shift", return_value=shift
        ) as prepare:
            np.testing.assert_array_equal(tool.shape(points, None, None, 0), points)
            prepare.assert_not_called()
            full = tool.shape(points, None, None, 1)
            half = tool.shape(points, None, None, 0.5)
        np.testing.assert_array_equal(full[0] * [-1, 1, 1], full[1])
        np.testing.assert_array_equal(full[2], points[2])
        np.testing.assert_array_equal(full[:, 1], points[:, 1])
        self.assertGreater(np.linalg.norm(full - points), 0)
        np.testing.assert_allclose(half, (full + points) / 2)

    def test_invalid_source(self):
        self.assertIs(replay_review.RECIPES[tool.STAGE][0], tool.from_reviews)
        for value in (True, -1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                tool.shape(None, None, None, value)
        with self.assertRaises(ValueError):
            tool.apply_generated(b"other", 1, b"other")
