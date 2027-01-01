import unittest
from unittest.mock import patch

import numpy as np

from scripts import review_head_contours as contours
from workflow.domains.modeling_studio import jaw_inset


class HeadContourTests(unittest.TestCase):
    def test_visible_regions_and_hidden_nose(self):
        xyz = np.array(
            [
                [0, 925, 0],
                [0, 865, 85],
                [0, 837, 83],
                [0, 793, 99],
                [0, 750, 65],
                [0, 793, -90],
            ]
        )
        areas = contours.regions(xyz)
        np.testing.assert_array_equal(
            np.stack(list(areas.values())), np.eye(5, 6, dtype=bool)
        )

    def test_fixed_calibration_and_missing_region(self):
        _y, x = np.indices((60, 60))
        relative = x / 60
        depth = relative * 50 + 2
        mask = np.ones_like(x, dtype=bool)
        xyz = np.zeros((60, 60, 3))
        xyz[:] = [0, 750, 65]
        regions = contours.regions(xyz)
        _, report = contours.compare(
            [(depth, mask, regions), (depth + 2, mask, regions)], mask, relative
        )
        self.assertEqual(report["regions"]["nose"]["measurements"], [])
        before, after = report["regions"]["jaw"]["measurements"]
        self.assertAlmostEqual(before["mae"], 0)
        self.assertAlmostEqual(after["mae"], 2)

    def test_symmetric_inset_protects_lower_neck_and_internal_points(self):
        right = np.array([[27, 741, 25], [32, 742, 28], [21, 720, 25]]) / 1000
        p = np.vstack([right, right * [-1, 1, 1], right + [0, 0, 0.002]])
        faces = np.array([[0, 1, 2], [3, 5, 4], [6, 7, 8]])
        with (
            patch.object(jaw_inset.replay_lashes, "SOCKET_START", 6),
            patch.object(
                jaw_inset.facial_detail,
                "residuals",
                return_value=(np.zeros(len(p)), {}),
            ),
        ):
            q = jaw_inset.shape(p, faces, 1)
        np.testing.assert_allclose(q[:3] * [-1, 1, 1], q[3:6])
        np.testing.assert_array_equal(q[[2, 5, 6, 7, 8]], p[[2, 5, 6, 7, 8]])
        self.assertLess(q[0, 0], p[0, 0])
        self.assertLess(q[1, 1], p[1, 1])
        with self.assertRaises(ValueError):
            jaw_inset.apply_generated(b"wrong", 1)
        with self.assertRaises(ValueError):
            jaw_inset.shape(p, faces, np.nan)

    def test_holdout_calibration_distinguishes_constant_shift(self):
        _, x = np.indices((80, 80))
        relative = x / 80
        depth = relative * 30
        mask = np.ones_like(x, dtype=bool)
        selected = (x >= 25) & (x < 45)
        regions = {"nose": selected}
        report = contours.sensitivity(
            [(depth, mask, regions), (depth + 8, mask, regions)],
            relative,
            mask,
            "nose",
            selected,
            depth,
        )
        self.assertLess(report["calibrationPixels"], int((~selected).sum()))
        after = report["measurements"][1]
        self.assertAlmostEqual(after["excludedFitMae"], 8)
        self.assertAlmostEqual(after["centeredMae"], 0)
        self.assertAlmostEqual(after["interiorMae"], 8)

    def test_jaw_limits_require_each_view_and_surface(self):
        from workflow.domains.modeling_studio import jaw_limits as limits

        rows = [
            {"slot": slot, "meanAbsPx": mean, "maxAbsPx": peak}
            for slot, (mean, peak) in limits.LIMITS.items()
        ]
        self.assertTrue(limits.assess(rows, 0.017)["numericPassed"])
        for value in (None, 0.01701):
            self.assertFalse(limits.assess(rows, value)["numericPassed"])
        rows[-1]["maxAbsPx"] = 7
        self.assertFalse(limits.assess(rows, 0.015)["numericPassed"])
        with self.assertRaises(ValueError):
            limits.assess(rows[:-1], 0.015)
        with self.assertRaises(ValueError):
            limits.assess(rows, np.nan)

    def test_texture_cannot_clear_shape_failure(self):
        from scripts import assess_modeling_head as audit

        grades = dict.fromkeys(audit.FORM_PARTS, "B")
        self.assertEqual(audit.verified_grades(grades, {}), {})
        form = {"earOuter": "C", "jaw": "A"}
        self.assertEqual(
            audit.verified_grades(grades, form), {"earOuter": "C", "jaw": "B"}
        )
        self.assertEqual(audit.verified_grades({"jaw": "C"}, {}), {"jaw": "C"})

    def test_recover_diffuse_light_without_texture(self):
        from scripts.review_skin_form import light_fit

        normals = np.tile(np.vstack([np.eye(3), -np.eye(3)]), (30, 1))
        direction = np.array([20, 30, 10])
        values = 160 + normals @ direction
        np.testing.assert_allclose(light_fit(normals, values), [160, *direction])
        with self.assertRaises(ValueError):
            light_fit(normals[:3], values[:3])
