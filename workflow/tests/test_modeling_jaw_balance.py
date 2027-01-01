import unittest

import numpy as np

from workflow.domains.modeling_studio import jaw_balance, replay_review


class JawBalanceTest(unittest.TestCase):
    def test_mirror_and_fixed_center_mouth_neck(self):
        points = (
            np.array(
                [
                    [23, 738, 57],
                    [-23, 738, 57],
                    [14, 737, 74],
                    [3, 731, 62],
                    [25, 754, 72],
                    [18, 725, 12],
                ]
            )
            / 1000
        )
        original = points.copy()
        result = jaw_balance.shape(points, 1)
        np.testing.assert_array_equal(points, original)
        np.testing.assert_array_equal(result[3:], points[3:])
        np.testing.assert_array_equal(result[:, ::2], points[:, ::2])
        self.assertEqual(result[0, 1], result[1, 1])
        self.assertLess(result[0, 1], points[0, 1])
        self.assertGreater(result[2, 1], points[2, 1])
        np.testing.assert_array_equal(jaw_balance.shape(points, 0), points)

    def test_invalid_options(self):
        for value in (True, -0.1, 1.2, float("nan")):
            with self.assertRaises(ValueError):
                jaw_balance.shape(None, value)
        with self.assertRaisesRegex(ValueError, "턱선"):
            replay_review.run(None, dict(stage="cheekVolume", jawBalanceStrength=1))
