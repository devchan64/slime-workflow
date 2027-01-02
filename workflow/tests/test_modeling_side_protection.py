import unittest
from unittest.mock import patch

import numpy as np

from scripts import rebuild_front_head as fresh


class SideProtectionTests(unittest.TestCase):
    def setUp(self):
        self.points = np.zeros((2, 3))
        self.mask = {slot: np.ones((8, 8), bool) for slot in fresh.review.VIEWS}
        self.bad = {slot: mask.copy() for slot, mask in self.mask.items()}
        self.bad[fresh.review.REAR][0] = False

    def apply(self, frames):
        with (
            patch.object(fresh, "silhouettes", side_effect=frames),
            patch.object(fresh, "interior_weights", return_value=np.ones(2)),
            patch.object(fresh, "contour_fit", return_value=self.points + 1) as fit,
        ):
            result, stats = fresh.guarded_contours(
                self.points, None, None, None, self.mask, None, None, self.mask
            )
            return result, stats, fit

    def test_weak_rear_stops_before_depth_fit(self):
        result, stats, fit = self.apply([self.bad, self.mask])
        fit.assert_not_called()
        np.testing.assert_array_equal(result, self.points)
        self.assertFalse(stats["trials"])

    def test_mapped_regression_retries_from_original(self):
        result, stats, _ = self.apply(
            [self.mask, self.mask, self.mask, self.bad, self.mask, self.mask]
        )
        np.testing.assert_array_equal(result, self.points + 0.5)
        self.assertEqual(stats["strength"], 0.5)

    def test_raw_regression_rolls_back(self):
        result, stats, _ = self.apply(
            [self.mask, self.mask] + [self.bad, self.mask] * 3
        )
        np.testing.assert_array_equal(result, self.points)
        self.assertEqual(stats["strength"], 0)
