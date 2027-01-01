import unittest

import numpy as np

from scripts import head_side_yaw as yaw


class SideYawTests(unittest.TestCase):
    def test_common_pixels_only_and_relative_scale(self):
        common = np.ones((40, 40), bool)
        common[:, :8] = False
        regions = yaw.fixed_regions(common, {"head": (0, 30, 0, 30)})
        self.assertFalse(regions["head"][:, :12].any())
        depth = np.indices(common.shape)[0].astype(float)
        actual = depth * 2 + 1
        actual[~common] = np.nan
        self.assertAlmostEqual(yaw.correlations(depth, actual, regions)["head"], 1)
        with self.assertRaises(ValueError):
            yaw.correlations(depth, np.zeros_like(depth), regions)

    def test_spacing_is_independent_of_shared_shift(self):
        samples = {
            "helix": [{"row": 5, "reference": 10, "positions": [13]}],
            "antihelix": [{"row": 5, "reference": 30, "positions": [33]}],
        }
        self.assertEqual(yaw.spacing_errors(samples), {5: 0})
        samples["antihelix"][0]["positions"] = [29]
        self.assertEqual(yaw.spacing_errors(samples), {5: -4})
        samples["antihelix"][0]["positions"] = [None]
        self.assertEqual(yaw.spacing_errors(samples), {5: None})

    def test_missing_region_is_not_scored(self):
        with self.assertRaises(ValueError):
            yaw.fixed_regions(np.zeros((414, 414), bool))
