import unittest

import numpy as np

from workflow.domains.modeling_studio import cheek_volume, replay_review


class CheekVolumeTest(unittest.TestCase):
    def test_symmetric_cheek_and_fixed_landmarks(self):
        points = (
            np.array(
                [
                    [49, 788, 61],
                    [-49, 788, 61],
                    [42, 768, 59],
                    [18, 788, 85],
                    [22, 762, 80],
                    [44, 815, 66],
                    [28, 745, 61],
                    [79, 800, -10],
                ]
            )
            / 1000
        )
        original = points.copy()
        result = cheek_volume.shape(points, 1)
        np.testing.assert_array_equal(points, original)
        np.testing.assert_array_equal(result[3:], original[3:])
        np.testing.assert_array_equal(result[0] * [-1, 1, 1], result[1])
        self.assertTrue(np.all(result[:3, 2] > original[:3, 2]))
        np.testing.assert_array_equal(cheek_volume.shape(points, 0), original)

    def test_invalid_options(self):
        for value in (True, -0.1, 1.2, float("nan")):
            with self.assertRaises(ValueError):
                cheek_volume.shape(None, value)
        with self.assertRaisesRegex(ValueError, "광대"):
            replay_review.run(None, dict(stage="freshFace", cheekStrength=1))
