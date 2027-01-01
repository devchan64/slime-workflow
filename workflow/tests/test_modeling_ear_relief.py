import unittest
import numpy as np
from workflow.domains.modeling_studio import (
    ear_placement,
    replay_ear_relief as relief,
    replay_review,
)


class ReliefTest(unittest.TestCase):
    def test_held_out_landmark_does_not_affect_fit(self):
        front = np.array([[1, 0, 0, 5], [0, 1, 0, 1]])
        side = np.array([[0, 0, 1, 0], [0, 1, 0, 0]])
        matrices = {0: front, 1: side, 2: front}
        marks = {0: [9, 4], 1: [2, 3], 2: [6, 8]}
        result = ear_placement.landmark_consistency(matrices, marks, [0, 1])
        np.testing.assert_allclose(result["pointMm"], [4, 3, 2])
        last = result["errors"][-1]
        self.assertTrue(last["heldOut"])
        self.assertAlmostEqual(last["distancePx"], 5)
        for slots in ([0, 2], [0, 0, 1], [0, 1, 2]):
            with self.assertRaises(ValueError):
                ear_placement.landmark_consistency(matrices, marks, slots)

    def test_controls_preserve_back_and_distinguish_ridge_and_bowl(self):
        points = np.array([[80, 814, -14], [80, 814, -14]])
        rows = np.array([42, 100])
        pieces = []
        for amounts in np.eye(3):
            delta = relief.offset_mm(points, rows, amounts)
            self.assertEqual(delta[0], 0)
            pieces.append(delta[1])
        self.assertGreater(pieces[0], 0)
        self.assertLess(pieces[1], 0)
        self.assertGreater(pieces[2], 0)
        self.assertAlmostEqual(
            sum(pieces), relief.offset_mm(points, rows, (1, 1, 1))[1]
        )

    def test_relief_is_stage_specific(self):
        self.assertIs(replay_review.RECIPES["earRelief"][0], relief.from_reviews)
        self.assertEqual(relief.strengths(dict(conchaStrength=0)), (1, 0, 1))
        for field in ("tragusStrength", "conchaStrength", "antihelixStrength"):
            for val in (True, -1, 1.1, float("nan")):
                with self.assertRaisesRegex(ValueError, "강도"):
                    replay_review.run(None, {"stage": "earRelief", field: val})
            with self.assertRaisesRegex(ValueError, "귀 내부"):
                replay_review.run(None, {"stage": "earAttachment", field: 0.5})
