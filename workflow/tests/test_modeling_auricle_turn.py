import unittest
from pathlib import Path
import numpy as np
from workflow.domains.modeling_studio import auricle_turn as turn, replay_review


class AuricleTurnTests(unittest.TestCase):
    def test_turn_and_inset_are_independent(self):
        p = (
            np.array(
                [[77, 812, -18], [-77, 812, -18], [69, 781, -9], [0, 812, 77]],
                dtype=float,
            )
            / 1000
        )
        np.testing.assert_array_equal(turn.shape(p, 0, 0), p)
        inset = turn.shape(p, 0, 1)
        self.assertAlmostEqual(inset[0, 0], 0.076)
        np.testing.assert_array_equal(inset[:, 1:], p[:, 1:])
        rotated = turn.shape(p, 6, 0)
        self.assertNotEqual(rotated[0, 2], p[0, 2])
        np.testing.assert_allclose(rotated[0] * [-1, 1, 1], rotated[1])
        np.testing.assert_array_equal(rotated[2:], p[2:])

    def test_invalid_parameters_and_stage(self):
        for angle, bowl in [(True, 0), (13, 0), (0, -2), (0, float("nan"))]:
            with self.assertRaises(ValueError):
                turn.shape(np.zeros((1, 3)), angle, bowl)
        for field in ("auricleTurnDeg", "conchaInsetMm"):
            with self.assertRaisesRegex(ValueError, "귓바퀴 회전"):
                replay_review.run(Path("."), {"stage": "lobuleWidth", field: 1})
        with self.assertRaisesRegex(ValueError, "기준본"):
            turn.apply_generated(b"wrong", 6, 1)
