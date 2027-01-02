import unittest
from unittest.mock import patch

import numpy as np

from scripts import head_neck_fair as neck


class NeckTests(unittest.TestCase):
    def test_mirror_step_reduces_inverting_shift(self):
        p = np.array([[1.0, 0.0, 0.0], [2.0, 0.0, 0.0], [1.0, 1.0, 0.0]])
        p = np.vstack((p, p * [-1, 1, 1]))
        d = np.zeros_like(p)
        d[[2, 5], 1] = -2
        q = neck.constrained_step(
            p, d, np.array([[0, 1, 2], [3, 5, 4]]), np.array([3, 4, 5, 0, 1, 2])
        )
        self.assertGreaterEqual(q[2, 1], 0.2)
        self.assertLess(q[2, 1], 1)
        np.testing.assert_array_equal(q[:3], q[3:] * [-1, 1, 1])

    def test_oral_and_center_excluded(self):
        f = np.empty((0, 3), int)
        p = np.array([[0.04, 0.75, 0.02], [-0.04, 0.75, 0.02]])
        with patch.object(neck, "LID_END", 0), self.assertRaises(ValueError):
            neck.polish(p, f, 1)
        p[:, 0] *= 0.25
        with self.assertRaises(ValueError):
            neck.polish(p, f, 1)
