import unittest

import numpy as np

from scripts import head_lid_seal as lids


class SealTests(unittest.TestCase):
    def test_matching_depth_and_symmetry(self):
        p = np.zeros((lids.LID_END + 2, 3))
        layers = p[lids.LID_START : lids.LID_END].reshape(2, 31, 112, 3)
        layers[0, :, :, 0] = np.linspace(0.02, 0.05, 112)
        layers[1, :, :, 0] = -layers[0, :, :, 0]
        layers[:, :, :, 2] = 0.07
        q = lids.seal(p, 0.075)
        a = q[lids.LID_START : lids.LID_END].reshape(2, 31, 112, 3)
        np.testing.assert_allclose(a[0], a[1] * [-1, 1, 1])
        np.testing.assert_allclose(a[:, 15, :, 2] - a[:, 16, :, 2], 0.00045)
        np.testing.assert_allclose(a[:, 15, :, 1] - a[:, 16, :, 1], 0.000075)
        np.testing.assert_array_equal(a[:, [0, -1]], layers[:, [0, -1]])
        np.testing.assert_array_equal(q[: lids.LID_START], p[: lids.LID_START])

    def test_invalid_source_and_drop(self):
        with self.assertRaises(ValueError):
            lids.build(b"bad", 0.075)
        with self.assertRaises(ValueError):
            lids.seal(np.empty((0, 3)), 0.12)
