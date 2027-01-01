import unittest
import numpy as np
from workflow.domains.modeling_studio import lid_crown, replay_review


class LidCrownTests(unittest.TestCase):
    def test_symmetric_and_local(self):
        points = (
            np.array(
                [
                    [33, 837, 69],
                    [20, 826, 69],
                    [-20, 826, 69],
                    [11, 826, 69],
                    [40, 850, 65],
                    [25, 809, 70],
                    [33, 837, 50],
                ]
            )
            / 1000
        )
        delta = lid_crown.displacement(points, 1)
        self.assertGreater(delta[0, 1], 0)
        self.assertLess(delta[1, 0], 0)
        np.testing.assert_array_equal(delta[2], delta[1] * [-1, 1, 1])
        np.testing.assert_array_equal(delta[3:], 0)
        np.testing.assert_array_equal(lid_crown.displacement(points, 0), 0)

    def test_invalid_input(self):
        for strength in (True, -1, float("nan"), 2):
            with self.assertRaises(ValueError):
                lid_crown.displacement(None, strength)
        with self.assertRaisesRegex(ValueError, "기준본"):
            lid_crown.apply_generated(b"wrong", 1)
        with self.assertRaisesRegex(ValueError, "윗눈꺼풀"):
            replay_review.run(None, dict(stage="socketTone", lidCrownStrength=0.5))
