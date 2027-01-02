import unittest

import numpy as np

from scripts import head_profile_plate as plate
from scripts import head_profile_smooth as smooth


class ProfileSmoothTests(unittest.TestCase):
    def test_mandible_section_uses_signed_contrast(self):
        mask = np.ones((414, 414), bool)
        _, x = np.indices(mask.shape, dtype=float)
        same, opposite = plate.mandible_sections([x, x + 2, -x], mask)
        self.assertAlmostEqual(same["mae"], 0)
        self.assertGreater(opposite["mae"], 0)
        self.assertTrue(same["completeCoverage"])
        self.assertEqual(same["reversedXY"], [])
        self.assertEqual(opposite["reversedXY"], opposite["pointsXY"])
        self.assertGreaterEqual(opposite["maxError"], opposite["mae"])
        damaged = x.copy()
        damaged[274, 187] = np.nan
        (partial,) = plate.mandible_sections([x, damaged], mask)
        self.assertFalse(partial["completeCoverage"])
        self.assertEqual(partial["missingXY"], [[187, 274]])
        self.assertEqual(len(partial["signedError"]), 7)
        with self.assertRaises(ValueError):
            plate.mandible_sections([x, x], ~mask)

    def test_reference_cheek_preserves_center_lids_ear_and_jaw(self):
        points = (
            np.array(
                [
                    [0, 810, 80],
                    [36, 821, 62],
                    [70, 812, 9],
                    [51, 780, 50],
                    [56, 813, 48],
                    [-56, 813, 48],
                ],
                float,
            )
            * 0.001
        )
        for sculpt in (smooth.reference_cheek, smooth.broad_cheek):
            result = sculpt(points)
            np.testing.assert_array_equal(result[:4], points[:4])
            np.testing.assert_allclose(result[4], result[5] * [-1, 1, 1])
            self.assertGreater(result[4, 0], points[4, 0])
            self.assertGreater(result[4, 2], points[4, 2])

    def test_mask_keeps_background_out(self):
        depth = np.full((140, 140), np.nan)
        depth[10:-10, 10:-10] = 64
        result = smooth.correction(depth, np.isfinite(depth))
        np.testing.assert_allclose(result, 0, atol=1e-10)

    def test_dent_and_bump_have_opposite_corrections(self):
        depth = np.full((180, 180), 64.0)
        depth[60, 60] -= 1
        depth[120, 120] += 1
        result = smooth.correction(depth, np.ones_like(depth, bool))
        self.assertGreater(result[60, 60], 0)
        self.assertLess(result[120, 120], 0)
        self.assertAlmostEqual(result[60, 60], -result[120, 120])

    def test_smooth_parabola_keeps_its_volume(self):
        y, x = np.indices((180, 180), dtype=float)
        depth = 80 - 0.001 * ((x - 90) ** 2 + (y - 90) ** 2)
        result = smooth.correction(depth, np.ones_like(depth, bool))
        self.assertLess(abs(result[90, 90]), 0.001)

    def test_jaw_metric_detects_local_ripples(self):
        depth = np.full((414, 414), 50.0)
        depth[290:294, 220:300] += 1
        values = plate.bend(depth)
        self.assertGreater(values["jaw"], 0)
        self.assertEqual(values["skull"], 0)

    def test_adjacent_neck_bump_is_not_hidden_by_center(self):
        depth = np.full((414, 414), 42.0)
        mask = np.ones_like(depth, bool)
        depth[355, 195] += 0.75
        self.assertEqual(plate.neck_section(depth, mask)["reboundMm"], 0)
        self.assertEqual(plate.neck_section(depth, mask, 195)["reboundMm"], 0.75)
        mask[355, 195] = False
        with self.assertRaises(ValueError):
            plate.neck_section(depth, mask, 195)

    def test_jaw_edit_detects_constant_neck_translation(self):
        mask = np.ones((414, 414), bool)
        original = np.full(mask.shape, 40.0)
        changed = original.copy()
        plate.verify_neck((original, mask), (changed, mask))
        changed[:, 175] += 0.1
        with self.assertRaisesRegex(ValueError, "175"):
            plate.verify_neck((original, mask), (changed, mask))
