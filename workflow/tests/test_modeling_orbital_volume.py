import unittest

import numpy as np

from scripts import head_orbital_volume as volume


class OrbitalTests(unittest.TestCase):
    def test_profile_preserves_contact_and_back(self):
        p = np.zeros((volume.LID_END, 3))
        layers = p[volume.LID_START :].reshape(2, 31, 112, 3)
        layers[..., 1] = 0.82
        layers[:, :, :56, 1] = 0.838
        layers[0, ..., 0] = 0.033
        layers[1, ..., 0] = -0.033
        moved = volume.shape(p, 0.35, 0.28, -1.8)
        q = moved[volume.LID_START :].reshape(layers.shape)
        np.testing.assert_array_equal(q[:, 15:], layers[:, 15:])
        np.testing.assert_array_equal(q[0], q[1] * [-1, 1, 1])
        self.assertAlmostEqual(q[0, 7, 0, 2], 0.00035)
        self.assertAlmostEqual(q[0, 7, -1, 2], 0.00028)

    def test_invalid_profile(self):
        with self.assertRaises(ValueError):
            volume.shape(np.empty((0, 3)), 0.8, 0.3, -1)
        with self.assertRaises(ValueError):
            volume.build(b"invalid", 0.35, 0.28, -1.8)

    def test_crease_respects_orbit_and_seam(self):
        p = np.tile([0.0385, 0.8436, 0.073], (volume.LID_END, 1))
        p[0, 0] *= -1
        p[2, 2] = 0.058
        q = volume.crease(p, 0.9)
        self.assertAlmostEqual(q[0, 2], 0.0721)
        self.assertEqual(q[0, 2], q[1, 2])
        self.assertEqual(q[2, 2], p[2, 2])
        layers = q[volume.LID_START :].reshape(2, 31, 112, 3)
        np.testing.assert_array_equal(layers[:, 15:17, :, 2], 0.073)
        with self.assertRaises(ValueError):
            volume.crease(p, 2)

    def test_crease_shift(self):
        ref = np.full((414, 414, 3), 180, np.uint8)
        x, y = volume.CREASE_SAMPLES.T
        ref[y, x, 1] = 130
        report = volume.crease_report(ref, np.roll(ref, 1, axis=0))
        self.assertEqual(report["darkestRowMaePx"], 1)
        self.assertAlmostEqual(report["greenMae"], 100 / 6)
