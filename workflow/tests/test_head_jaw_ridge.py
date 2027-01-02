import unittest
import numpy as np
from scripts.head_jaw_ridge import trace_ridge, vertical_relief


class RidgeTests(unittest.TestCase):
    def test_isolated_peak_does_not_switch_tracks(self):
        depth = np.zeros((50, 40))
        depth[:30] = 1
        depth[:10, 17:21] += 1.6
        rows = trace_ridge(depth, np.ones_like(depth, bool), (3, 37), (5, 40), sigma=1)
        self.assertTrue(np.all(abs(rows - 30) <= 1))

    def test_missing_column_and_flat_field(self):
        depth = np.zeros((50, 40))
        mask = np.ones_like(depth, bool)
        with self.assertRaises(ValueError):
            trace_ridge(depth, mask, (3, 37), (5, 40))
        depth[:30] = 1
        mask[:, 20] = False
        with self.assertRaises(ValueError):
            trace_ridge(depth, mask, (3, 37), (5, 40))

    def test_relief_ignores_background_and_preserves_reference_features(self):
        target = np.ones((50, 40))
        target[12] = 3
        actual = target.copy()
        actual[22] -= 0.5
        actual[:, :3] = np.nan
        valid = np.isfinite(actual)
        shift = vertical_relief(actual, target, valid)
        self.assertTrue(np.all(shift[~valid] == 0))
        self.assertGreater(shift[22, 10], 0.4)
        self.assertLess(abs(shift[12, 10]), 0.03)
        with self.assertRaises(ValueError):
            vertical_relief(actual, target, ~valid)
