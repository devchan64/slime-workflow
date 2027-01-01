import unittest
from unittest.mock import patch

import numpy as np
from scripts import review_jaw_symmetry as jaw


class JawSymmetryTest(unittest.TestCase):
    def test_common_offset_and_opposite_reference_offsets(self):
        result = jaw.paired_error([[1, 2, 4], [5, 4, 2]], [[3, 5, 0], [3, 5, 0]])
        self.assertEqual(result["correctionMm"], [0, -1, 2])
        self.assertAlmostEqual(
            result["symmetricModelMAEMm"], result["symmetricMinimumMAEMm"] + 1
        )

    def test_projected_asymmetry_is_not_a_shape_correction(self):
        result = jaw.paired_error([[1], [3]], [[1], [3]])
        self.assertEqual(result["observedMAEMm"], 0)
        self.assertEqual(result["meanProjectionGapMm"], 2)
        self.assertEqual(result["outsideIntervalMAEMm"], 0)

    def test_missing_side(self):
        with self.assertRaises(ValueError):
            jaw.paired_error([[0], [np.nan]], [[2], [3]])

    def test_background_and_neck_are_not_chin(self):
        def camera(points, slot, view):
            offset = (jaw.appearance.FRAME_IMAGE_SHAPE[0] - jaw.head_sheet.SIZE) // 2
            return np.column_stack(
                [points[:, 2] * 1000, offset + 830 - points[:, 1] * 1000, points[:, 0]]
            )

        mask = np.zeros((180, 100), bool)
        mask[:100] = True
        with patch.object(jaw.depth_contours, "project", camera):
            np.testing.assert_allclose(jaw.underside(mask, 2, {}), 730.5)
            for value in [True, False]:
                mask[:, 50] = value
                with self.assertRaises(ValueError):
                    jaw.underside(mask, 2, {})
