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


class JawTests(unittest.TestCase):
    def test_plane_and_mirror(self):
        from scripts import head_jaw_fair as jaw

        side = (
            np.array([[40, 750, 0], [42, 750, 0], [41, 752, 1], [80, 790, 2]], float)
            / 1000
        )
        p = np.vstack((side, side * jaw.MIRROR))
        f = np.array([[0, 1, 2], [4, 6, 5]])
        q = jaw.polish(p, f, 1)
        np.testing.assert_array_equal(q[:4], q[4:] * jaw.MIRROR)
        np.testing.assert_array_equal(q[[3, 7]], p[[3, 7]])
        self.assertLess(q[2, 2], p[2, 2])
        with self.assertRaises(ValueError):
            jaw.polish(p[:4], f[:1], 1)
