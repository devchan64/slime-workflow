import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import jaw_transition as jaw
from workflow.domains.modeling_studio import replay_review


class JawTransitionTest(unittest.TestCase):
    def test_registration_and_source_guard(self):
        self.assertIn(jaw.STAGE, replay_review.REVIEW_STAGES)
        with self.assertRaises(ValueError):
            jaw.apply_generated(b"wrong-source", 1)

    def test_zero_and_invalid_strength(self):
        points = np.zeros((1, 3))
        result = jaw.shape(points, None, 0)
        np.testing.assert_array_equal(result, points)
        self.assertFalse(np.shares_memory(result, points))
        for strength in (True, -1, 2, float("nan"), 1):
            with self.assertRaises(ValueError):
                jaw.shape(points, None, strength)

    def test_reflection_and_internal_lock(self):
        half = np.array([[0.042, 0.750, i * 0.001] for i in range(16)])
        points = np.vstack([half, half * [-1, 1, 1], [0.042, 0.750, 0.022]])
        normals = np.tile([0, 0, 1], (len(points), 1))
        with (
            patch.object(jaw.facial_detail.lash, "SOCKET_START", 32),
            patch.object(jaw.facial_detail, "residuals", return_value=(np.ones(33), {})),
            patch.object(jaw.surface, "calculate_vertex_normals", return_value=normals),
        ):
            moved = jaw.shape(points, None, 1)
        self.assertTrue(np.all(moved[:16, 2] > half[:, 2]))
        np.testing.assert_allclose(moved[:16] * [-1, 1, 1], moved[16:32])
        np.testing.assert_array_equal(moved[-1], points[-1])
