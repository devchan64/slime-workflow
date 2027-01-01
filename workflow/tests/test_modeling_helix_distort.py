import unittest

import numpy as np

from scripts import head_helix as helix
from scripts import head_helix_distort as warp


class DistortTests(unittest.TestCase):
    def test_shifted_mask_preserves_neck_gap_and_background(self):
        reference = np.zeros((32, 32), bool)
        reference[3:27, 6:24] = True
        reference[18:21, 11:15] = False
        actual = np.roll(reference, (2, 1), axis=(0, 1))
        values = np.where(actual, 10.0, np.nan)
        field, valid = warp.pull(values, actual, warp.head_map(reference, actual))
        np.testing.assert_array_equal(valid, reference)
        np.testing.assert_allclose(field[valid], 10)

    def test_incompatible_masks_rejected(self):
        mask = np.ones((20, 20), bool)
        split = mask.copy()
        split[4:6, 6:10] = False
        with self.assertRaises(ValueError):
            warp.head_map(mask, split)

    def test_identity_and_open_rim(self):
        shape = (414, 414)
        radius = np.full(helix.ANGLES.shape, 32.0)
        base = warp.helix_map(shape, radius, radius)
        np.testing.assert_allclose(base, np.indices(shape))
        mapping = warp.helix_map(shape, radius, radius + 3)
        np.testing.assert_allclose(mapping[:, 210, 128], [210, 125])
        np.testing.assert_allclose(mapping[:, 210, 160], [210, 160])
        np.testing.assert_allclose(mapping[:, 210, 192], [210, 192])

    def test_project_residual_moves_values_without_adding_coordinate_shift(self):
        coords = np.indices((8, 8), dtype=float)
        coords[1] += 1
        valid = np.ones((8, 8), bool)
        values = np.zeros((8, 8))
        values[3, 3] = 2
        mapped, weights = warp.project_residual(values, valid, coords)
        self.assertEqual(mapped[3, 4], 2)
        self.assertEqual(np.count_nonzero(mapped), 1)
        self.assertTrue(np.all(weights[:, 0] == 0))

    def test_reject_unmatched_silhouette_before_edit(self):
        from unittest.mock import patch

        mask = np.ones((414, 414), bool)
        depth = np.ones_like(mask, float)
        invalid = mask.copy()
        invalid[100, 100] = False
        with (
            patch.object(warp, "align", return_value=(depth, invalid, None, {})),
            self.assertRaisesRegex(ValueError, "실루엣"),
        ):
            warp.edit_residual(depth, mask, depth, mask)

    def test_inward_residual_is_bounded_and_preserves_depressions(self):
        baseline = np.arange(100, dtype=float).reshape(10, 10)
        reference = baseline * 0.25 + 5
        candidate = baseline.copy()
        candidate[3, 4] += 100
        candidate[4, 5] -= 10
        mask = np.ones_like(baseline, dtype=bool)
        shift = warp.inward_residual(reference, baseline, candidate, mask)
        self.assertTrue(np.all((shift >= -6) & (shift <= 0)))
        self.assertEqual(shift[4, 5], 0)
        self.assertLess(shift[3, 4], -5)
        self.assertAlmostEqual(shift[2, 2], 0)

    def test_tragus_rejects_unmapped_or_missing_boundary(self):
        _, x = np.indices((414, 414))
        mask = np.ones_like(x, bool)
        ref = (x >= 180).astype(float)
        shifted = (x >= 184).astype(float)
        with self.assertRaisesRegex(ValueError, "정합"):
            warp.tragus_residual(ref, ref, shifted, mask)
        mask[226, 183] = False
        with self.assertRaisesRegex(ValueError, "누락"):
            warp.tragus_edge(ref, mask)

    def test_tragus_leaves_matched_face_and_outer_rim_intact(self):
        _, x = np.indices((414, 414))
        mask = np.ones_like(x, bool)
        ref = (x >= 180).astype(float) * 10
        model = ref.copy()
        model[220:240, 171:179] += 3
        residual = warp.tragus_residual(ref, ref, model, mask)
        self.assertLess(residual[229, 175], 0)
        np.testing.assert_array_equal(residual[model == ref], 0)

    def test_bowl_preserves_lower_boundary_and_rejects_shifted_tragus(self):
        _, x = np.indices((414, 414))
        mask = np.ones_like(x, bool)
        ref = (x >= 180).astype(float) * 10
        model = ref.copy()
        model[221:245, 165:173] += 3
        delta = warp.tragus_residual(ref, ref, model, mask, bowl=True)
        self.assertLess(delta[227, 168], 0)
        np.testing.assert_array_equal(delta[237:], 0)
        np.testing.assert_array_equal(delta[model == ref], 0)
        with self.assertRaisesRegex(ValueError, "정합"):
            warp.tragus_residual(ref, ref, np.roll(model, 5, axis=1), mask, bowl=True)

    def test_upper_rim_fades_at_edge_and_excludes_lower_ear(self):
        lines = np.tile([32.0, 26.0, 22.0], (len(warp.helix.ANGLES), 1))
        weights = warp.upper_rim_weight((414, 414), lines)
        self.assertGreater(weights[178, 160], 0.99)
        self.assertEqual(weights[170, 160], 0)
        self.assertEqual(weights[210:, :].max(), 0)
        lines[:, 1] = lines[:, 0]
        with self.assertRaisesRegex(ValueError, "능선"):
            warp.upper_rim_weight((414, 414), lines)

    def test_ridge_tracks_three_lines_without_inverting_intervals(self):
        count = len(warp.helix.ANGLES)
        source = np.tile([32.0, 30.0, 22.0], (count, 1))
        target = np.tile([33.0, 26.0, 21.0], (count, 1))
        radius = np.arange(20.0, 36.0, 0.25)
        angle = np.zeros_like(radius)
        moved = radius + warp.radial_shift(radius, angle, source, target)
        np.testing.assert_allclose(moved[[8, 40, 48]], [21, 26, 33])
        self.assertTrue((np.diff(moved) > 0).all())
        source[0, 1] = source[0, 2]
        with self.assertRaisesRegex(ValueError, "순서"):
            warp.radial_shift(radius, angle, source, target)

    def test_interior_requires_groove_and_tragus_correspondence(self):
        _, x = np.indices((414, 414))
        valid = np.ones_like(x, bool)
        ref = (x >= 180).astype(float)
        lines = np.tile([32.0, 26.0, 22.0], (len(warp.helix.ANGLES), 1))
        weight = warp.interior_weight(ref, ref, valid, lines, lines)
        self.assertEqual(weight[210, 160], 1)
        self.assertEqual(weight[210, 138], 0)
        self.assertEqual(weight[:, 180:].max(), 0)
        with self.assertRaisesRegex(ValueError, "안쪽 골"):
            warp.interior_weight(ref, ref, valid, lines, lines + [0, 0, 3])
        with self.assertRaisesRegex(ValueError, "이주"):
            warp.interior_weight(ref, np.roll(ref, 5, axis=1), valid, lines, lines)

    def test_relief_anchor_does_not_change_with_candidate_coverage(self):
        y, x = np.indices((414, 414))
        mask = (x > 8) & (x < 405) & (y > 8) & (y < 405)
        ref = np.sin(x / 6) + np.cos(y / 7)
        mesh = 10 * ref + 17
        base = (mesh, mask, mesh, mask)
        cropped = mask.copy()
        cropped[:, :30] = False
        sample = (mesh, cropped, mesh, mask)
        initial = warp.relief_stages(ref, mask, [base, base])
        report = warp.relief_stages(ref, mask, [base, base, sample])
        self.assertEqual(initial["anchorSpanMm"], report["anchorSpanMm"])
        self.assertLess(report["commonPixels"], initial["commonPixels"])
        self.assertEqual(initial["samples"][0], report["samples"][0])
        self.assertLess(max(report["samples"][2]["both"].values()), 1e-10)
        with self.assertRaisesRegex(ValueError, "마스크"):
            warp.relief_stages(ref, mask, [base, (mesh, mask, mesh, cropped)])

    def test_section_peak_excludes_endpoints_and_missing_profiles(self):
        profiles = np.array(
            [
                [9, 0, 2, 0, 8],
                [1, 2, 3, 4, 5],
                [-3, -2, -1, -2, -3],
                [np.nan, 0, 2, 0, 1],
            ]
        )
        peaks = warp.interior_peaks(profiles, np.arange(-2, 3))
        self.assertEqual(peaks[0], 0)
        self.assertTrue(np.isnan(peaks[1:]).all())

    def test_section_without_peak_has_no_score(self):
        flat = np.zeros((414, 414))
        scores = warp.section_errors(flat, flat, np.ones_like(flat, bool))
        for zone in scores.values():
            self.assertEqual(zone["matched"], 0)
            self.assertIsNone(zone["meanPx"])
            self.assertIsNone(zone["p95Px"])

    def test_lobule_detects_falling_edge_and_rejects_missing_depth(self):
        y, _ = np.indices((414, 414))
        valid = np.ones_like(y, bool)
        step = (y < 261).astype(float)
        np.testing.assert_allclose(warp.lobule_edge(step, valid), 260.5)
        with self.assertRaisesRegex(ValueError, "하단"):
            warp.lobule_edge(1 - step, valid)
        valid[261, 160] = False
        with self.assertRaisesRegex(ValueError, "누락"):
            warp.lobule_edge(step, valid)

    def test_lobule_profile_requires_registered_boundary(self):
        y, _ = np.indices((414, 414))
        mask = np.ones_like(y, bool)
        ref = (y < 260).astype(float)
        with self.assertRaisesRegex(ValueError, "먼저 정합"):
            warp.lobule_profile(ref, np.roll(ref, 7, axis=0), ref, mask)
        mesh = ref.copy()
        mesh[247:251, 157:171] -= 0.2
        delta = warp.lobule_profile(ref, mesh, ref, mask)
        self.assertGreater(delta[249, 160], 0)
        np.testing.assert_array_equal(delta[260:], 0)
        np.testing.assert_array_equal(delta[:, 193:], 0)


class ProfileRegistrationTests(unittest.TestCase):
    def test_six_lines_before_and_after_mapping(self):
        mask = np.zeros((414, 414), bool)
        mask[15:390, 50:330] = True
        mask[250, 330:342] = True
        mask[273, 325:330] = False
        model = np.roll(mask, 3, axis=1)
        coords = warp.head_map(mask, model, facial=True)
        _, valid = warp.pull(model.astype(float), model, coords)
        lines = np.ones((len(helix.ANGLES), 3)) * 30
        raw = warp.line_errors(mask, model, lines, lines + 2)
        self.assertEqual(len(raw), 6)
        self.assertEqual(raw["philtrum"], 3)
        self.assertGreater(raw["helix"], 1)
        self.assertEqual(max(warp.line_errors(mask, valid, lines, lines).values()), 0)

    def test_nose_and_philtrum_height(self):
        mask = np.zeros((414, 414), bool)
        mask[15:390, 50:330] = True
        mask[250, 330:342] = True
        mask[273, 325:330] = False
        model = np.roll(mask, 2, axis=0)
        coords = warp.head_map(mask, model, facial=True)
        np.testing.assert_allclose(coords[0, [250, 273], 100], [252, 275])
        model[251] = False
        with self.assertRaises(ValueError):
            warp.head_map(mask, model, facial=True)

    def test_distance_rejects_missing_boundary(self):
        from scripts import head_profile_fit as fit

        mask = np.zeros((10, 10), bool)
        with self.assertRaises(ValueError):
            fit.distance(mask)
        mask[2:8, 2:8] = True
        field = fit.distance(mask)
        self.assertGreater(field[4, 4], 0)
        self.assertLess(field[0, 0], 0)
