import unittest
from unittest.mock import patch

import numpy as np
from workflow.domains.modeling_studio import concha_fit as fit, replay_review


class ConchaFitTest(unittest.TestCase):
    def test_strength_and_source(self):
        self.assertIs(replay_review.RECIPES[fit.STAGE][0], fit.from_reviews)
        self.assertEqual(len(fit.OFFSETS), len(fit.ANCHORS))
        for invalid in (-1, 1.001, True, float("nan")):
            with self.assertRaises(ValueError):
                fit.shape(None, invalid)
        with self.assertRaises(ValueError):
            fit.apply_generated(b"other", 1, b"")

    def test_mirror_falloff_and_internal_protection(self):
        points = np.array(
            [
                [0.074, 0.816, -0.015],
                [-0.074, 0.816, -0.015],
                [0.060, 0.816, -0.015],
                [0.074, 0.816, -0.015],
            ]
        )
        source = points.copy()
        with patch.object(fit.replay_lashes, "SOCKET_START", 3):
            full = fit.shape(points, 1)
            half = fit.shape(points, 0.5)
            np.testing.assert_array_equal(points, source)
            np.testing.assert_array_equal(fit.shape(points, 0), source)
            np.testing.assert_array_equal(full[2:], source[2:])
            np.testing.assert_array_equal(full[0] * [-1, 1, 1], full[1])
            self.assertGreater(np.linalg.norm(full - source), 0)
            np.testing.assert_allclose(half, (full + source) / 2)
