import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import chin_transition as chin
from workflow.domains.modeling_studio import replay_review


class ChinTransitionTest(unittest.TestCase):
    def test_symmetric_skin_only(self):
        points = (
            np.array(
                [
                    [6, 735, 32],
                    [-6, 735, 32],
                    [0, 735, 45],
                    [12, 735, 32],
                    [0, 735, 64],
                    [0, 735, 32],
                ]
            )
            / 1000
        )
        before = points.copy()
        with patch.object(chin.replay_lashes, "SOCKET_START", 5):
            moved = chin.shape(points, 1)
            np.testing.assert_array_equal(chin.shape(points, 0), before)
            np.testing.assert_allclose(chin.shape(points, 0.5), (before + moved) / 2)
        np.testing.assert_array_equal(points, before)
        np.testing.assert_array_equal(moved[3:], before[3:])
        np.testing.assert_array_equal(moved[:, ::2], before[:, ::2])
        self.assertEqual(moved[0, 1], moved[1, 1])
        self.assertGreater(moved[0, 1], before[0, 1])
        self.assertLess(moved[2, 1], before[2, 1])

    def test_guard(self):
        self.assertIn(chin.STAGE, replay_review.REVIEW_STAGES)
        for value in (True, -1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                chin.shape(None, value)
        with self.assertRaises(ValueError):
            chin.apply_generated(b"unrelated", 1)
