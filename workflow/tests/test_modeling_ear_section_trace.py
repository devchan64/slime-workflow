import unittest
import numpy as np
from scripts.ear_section_trace import rising_edge, trace
from scripts.review_ear_landmarks import (
    CENTERS,
    SIDE_SLOT,
    CROP_HALF,
    CROP_TOP,
    SIDE_POSTERIOR,
)


class EarSectionTest(unittest.TestCase):
    def test_missing_rear_band_is_not_a_perfect_match(self):
        from scripts.ear_section_trace import rear_width, REAR_RIM_MARKS

        depth = np.zeros((512, 512))
        result = rear_width((depth, depth.astype(bool)))
        self.assertEqual(result["matched"], 0)
        self.assertEqual(result["missing"], len(REAR_RIM_MARKS))
        self.assertIsNone(result["widthMaePx"])
        self.assertIsNone(result["centerMaePx"])

    def test_excludes_background_and_smooth_slope(self):
        depth = np.array([0.0, 70.0, 71.0, 73.0, 60.0])
        mask = np.array([False, True, True, True, True])
        self.assertIsNone(rising_edge(depth, mask))
        depth[3] = 85.0
        self.assertEqual(rising_edge(depth, mask), (3, 14.0))

    def test_occluded_edge_keeps_side_error_but_excludes_rear_depth(self):
        depth = np.zeros((256, 256))
        mask = np.ones_like(depth, dtype=bool)
        corners = np.zeros((*mask.shape, 3), dtype=int)
        weights = np.zeros_like(corners, dtype=float)
        y, x = SIDE_POSTERIOR[0]
        pixel = CROP_TOP + y, CENTERS[SIDE_SLOT] - CROP_HALF + x + 2
        depth[pixel] = 10
        weights[pixel] = [1, 0, 0]
        frame = depth, mask, None, corners, weights
        projected = np.array(
            [[2.0, 2.0, 1.0], [0.0, 0.0, 2.0], [6.0, 0.0, 2.0], [0.0, 6.0, 2.0]]
        )
        result = trace(frame, projected, np.array([[1, 2, 3]]), depth, mask)
        self.assertEqual(result["missing"], 9)
        self.assertEqual(result["maePx"], 2)
        self.assertTrue(result["rows"][0]["rearHidden"])
        self.assertIsNone(result["rows"][0]["rearResidualMm"])


class RearBandTest(unittest.TestCase):
    def test_order_and_visibility(self):
        from scripts.ear_section_trace import rear_band

        depth = np.array([30.0, 10.0, 11.0, 25.0, 26.0, 13.0, 12.0])
        mask = np.ones(len(depth), bool)
        self.assertEqual(rear_band(depth, mask), (3, 5))
        self.assertIsNone(rear_band(depth[:5], mask[:5]))
        mask[4] = False
        self.assertIsNone(rear_band(depth, mask))


class RearDropTest(unittest.TestCase):
    def test_keep_strongest_but_identify_earlier_boundary(self):
        from scripts.ear_section_trace import (
            rear_width,
            REAR_SLOT,
            CENTERS,
            CROP_TOP,
            CROP_HALF,
        )

        depth = np.zeros((414, 414))
        x = CENTERS[REAR_SLOT] - CROP_HALF
        row = CROP_TOP + 55
        depth[row, x + 68 : x + 108] = 18
        depth[row, x + 108 : x + 113] = 11
        result = rear_width((depth, np.ones_like(depth, bool)))
        self.assertEqual(result["earlierDropRows"], [55])
        self.assertEqual(result["rows"][0]["firstDropPx"], 108)
        self.assertEqual(result["rows"][0]["actual"], [68, 113])


class InnerFoldTest(unittest.TestCase):
    def test_location_does_not_follow_reference(self):
        from scripts.ear_section_trace import inner_fold

        for target in (70, 90):
            result = inner_fold([4, 5, 4, 3, 2, 3, 4, 5, 4], 70, target)
            self.assertEqual(result["column"], 74)
            self.assertEqual(result["offsetPx"], 74 - target)
            self.assertEqual(result["prominenceMm"], 3)

    def test_no_fold_or_occlusion(self):
        from scripts.ear_section_trace import inner_fold

        for values in (
            [1, 2, 3, 4],
            [5, 1, 1, 1, 5],
            [3, 2, np.nan, 2, 3],
            [4, 4, 3.9, 4, 4],
        ):
            self.assertIsNone(inner_fold(values, 70, 80))
