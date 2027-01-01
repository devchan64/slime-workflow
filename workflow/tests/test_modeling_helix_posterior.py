import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import helix_posterior as tool
from workflow.domains.modeling_studio import replay_review


class HelixPosteriorTest(unittest.TestCase):
    def test_locked_and_mirrored(self):
        half = (
            np.array(
                [[-85, 825, -36], [-87, 824, -34], [-89, 824, -33], [-87, 823, -34]],
                float,
            )
            * 0.001
        )
        points = np.vstack([half, half * [-1, 1, 1]])
        faces = np.array([[0, 1, 2], [1, 3, 2], [4, 6, 5], [5, 6, 7]])

        def render(p, f, slot, view):
            return None, None, np.array([[4, 5, 6]]), None

        with patch.object(tool.depth_contours, "rasterize", side_effect=render):
            result = tool.shape(points, faces, [None, None], 1)
        np.testing.assert_array_equal(result[:3], points[:3])
        np.testing.assert_array_equal(result[:4] * [-1, 1, 1], result[4:])
        self.assertLess(result[3, 2], points[3, 2])

    def test_recipe(self):
        self.assertIs(replay_review.RECIPES[tool.STAGE][0], tool.from_reviews)
        for bad in [True, -1, 1.1, float("nan")]:
            with self.assertRaises(ValueError):
                tool.shape(None, None, None, bad)
        with self.assertRaises(ValueError):
            tool.apply_generated(b"bad", 1, b"bad")

    def test_batch_reuses_shift_and_rejects_invalid_input_before_work(self):
        points = np.zeros((2, 3))
        shift = (np.array([0]), np.array([1]), np.array([2.0]))
        with patch.object(tool, "prepare_shift", return_value=shift) as prepare:
            with self.assertRaises(ValueError):
                next(tool.shape_many(points, None, None, (0.5, False)))
            self.assertEqual(list(tool.shape_many(points, None, None, ())), [])
            list(tool.shape_many(points, None, None, (0, 0)))
            prepare.assert_not_called()
            models = list(tool.shape_many(points, None, None, iter([1, 0, 0.5, 1])))
            prepare.assert_called_once()
        models[0][0, 2] = 99
        np.testing.assert_array_equal(models[1], points)
        np.testing.assert_allclose(models[2][:, 2], -0.001)
        np.testing.assert_allclose(models[3][:, 2], -0.002)
