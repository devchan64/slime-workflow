import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import chin_relief as relief
from workflow.domains.modeling_studio import replay_review


class ChinReliefTest(unittest.TestCase):
    def test_bounds_and_source(self):
        self.assertIn(relief.STAGE, replay_review.REVIEW_STAGES)
        with self.assertRaises(ValueError):
            relief.apply_generated(b"wrong", 1, b"wrong")
        for value in [True, 1.1, -1, float("nan")]:
            with self.assertRaises(ValueError):
                relief.shape(None, None, None, value)
        points = np.zeros((3, 3))
        self.assertFalse(np.shares_memory(points, relief.shape(points, None, None, 0)))

    def test_center_and_mirror(self):
        points = (
            np.array([[0, 735, 32], [6, 735, 32], [-6, 735, 32], [8, 735, 32]]) / 1000
        )
        with (
            patch.object(relief.replay_lashes, "SOCKET_START", 3),
            patch.object(
                relief.facial_detail, "residuals", return_value=(np.ones(4) * 0.01, {})
            ),
            patch.object(
                relief.surface,
                "calculate_vertex_normals",
                return_value=np.ones_like(points),
            ),
            patch.object(
                relief.silhouette_guard, "protect", side_effect=lambda p, q, *a, **kw: q
            ) as guard,
        ):
            result = relief.shape(points, None, [], 1)
        guard.assert_called_once()
        self.assertEqual(result[0, 0], 0)
        self.assertGreater(result[1, 1], points[1, 1])
        np.testing.assert_array_equal(result[1] * [-1, 1, 1], result[2])
        np.testing.assert_array_equal(points[3], result[3])
