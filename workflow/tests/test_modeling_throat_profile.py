import unittest
from unittest.mock import patch

import numpy as np

from scripts import head_throat_profile as throat


class ThroatTests(unittest.TestCase):
    def test_source_lock(self):
        with self.assertRaises(ValueError):
            throat.build(b"wrong source", 0.65)

    def test_unfold_pair(self):
        p = (
            np.array(
                [
                    [-8.8034, 732.31, 27.7455],
                    [-8.3481, 732.4478, 27.8344],
                    [0, 732.7741, 28.3168],
                ]
            )
            * 0.001
        )
        p = np.vstack((p, p[:2] * [-1, 1, 1]))
        f = np.array([[0, 1, 2], [2, 4, 3]])
        with patch.object(throat, "THROAT_PAIR", [1, 4]):
            q = throat.unfold(p, f)
        np.testing.assert_array_equal(q[:2], q[3:] * [-1, 1, 1])
        self.assertAlmostEqual(p[1, 1] - q[1, 1], 0.00035)
        a, b, c = q[f].transpose(1, 0, 2)
        self.assertTrue(np.all(np.cross(b - a, c - a)[:, 2] > 0))

    def test_mouth_lock_and_strength(self):
        p = np.array([[0.008, 0.73, 0.026]] * 2)
        with patch.object(throat, "LID_END", 1):
            q = throat.shape(p, 0.65)
        self.assertGreater(q[0, 2], p[0, 2])
        np.testing.assert_array_equal(q[1], p[1])
        np.testing.assert_array_equal(throat.shape(p, 0), p)
        with self.assertRaises(ValueError):
            throat.shape(p, 1)
