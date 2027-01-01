import unittest

import numpy as np

from scripts import head_depth_calibration as calibration


class DepthCalibrationTests(unittest.TestCase):
    def test_held_out_cheek_does_not_set_scale(self):
        field = np.indices((414, 414), dtype=float)[1] / 100
        actual = field * 4 + 20
        field[211:248, 255:296] += 3
        mapped, gain = calibration.relative_fit(
            field, actual, slice(233, 241), slice(255, 296), calibration.COMBINED
        )
        self.assertAlmostEqual(gain, 4)
        self.assertAlmostEqual(mapped[220, 280] - actual[220, 280], 12)

    def test_outline_recovers_known_mapping(self):
        y, x = np.indices((414, 414))
        ref = y.astype(float)
        _, params = calibration.outline_fit(ref, x <= 2 * y + 10, 0, 1)
        np.testing.assert_allclose(params, [2, 10])

    def test_reject_flat_or_missing_depth(self):
        field = np.ones((414, 414))
        with self.assertRaises(ValueError):
            calibration.relative_fit(
                field, field, slice(233, 241), slice(255, 296), calibration.COMBINED
            )
        field[56] = np.nan
        with self.assertRaises(ValueError):
            calibration.outline_fit(field, np.ones_like(field, bool), 0, 1)
