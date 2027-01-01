import unittest

import numpy as np

from scripts import head_surface_restore as restore


class RestoreTests(unittest.TestCase):
    def test_protected_landmarks_and_symmetric_cheek(self):
        points = (
            np.array(
                [
                    [34, 829, 65],
                    [0, 769, 87],
                    [0, 800, 100],
                    [81, 816, -23],
                    [48, 793, 55],
                    [45, 873, 55],
                ],
                float,
            )
            / 1000
        )
        weight = restore.skin_weights(points)
        np.testing.assert_array_equal(weight[:4], 0)
        self.assertTrue((weight[4:] > 0).all())
        np.testing.assert_array_equal(weight, restore.skin_weights(points * [-1, 1, 1]))
