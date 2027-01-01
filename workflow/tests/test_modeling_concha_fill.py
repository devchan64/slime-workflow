import unittest
from unittest.mock import patch

import numpy as np

from scripts import head_concha_fill as fill


class ConchaFillTests(unittest.TestCase):
    def setUp(self):
        self.points = np.array([[1.0, 0, 0], [-1.0, 0, 0], [0, 1, 0], [0, 0, 1]])
        self.faces = np.array([[0, 1, 2], [0, 3, 1], [1, 3, 2], [2, 3, 0]])
        self.part = self.points, self.faces

    def test_relaxation_keeps_mirrored_vertices_and_inactive_points(self):
        points = self.points * 0.08
        camera = np.array([170.0, 214.0, 0.0]), np.eye(3)[[1, 2, 0]] * [-1, 1, 1]
        with patch.object(fill.ear.review, "camera", return_value=camera):
            result, faces = fill.relax_folds(points, self.faces, None, 1)
            self.assertLess(result[0, 0], points[0, 0])
            np.testing.assert_array_equal(result[2:], points[2:])
            self.assertEqual(
                fill.check_rebuilt((points, faces), (result, faces))["symmetryMm"], 0
            )
            limited, _ = fill.relax_folds(
                points, self.faces, None, 1, lock_clearance=True
            )
            self.assertLess(result[0, 0], limited[0, 0])
            self.assertLess(limited[0, 0], points[0, 0])
            points[0, 0] += 0.001
            with self.assertRaises(ValueError):
                fill.relax_folds(points, faces, None, 1)
        with self.assertRaises(ValueError):
            fill.run(None, None, None, relax=12)
        with self.assertRaises(ValueError):
            fill.run(None, None, None, lock_clearance=True)

    def test_closed_symmetric_shell(self):
        result = fill.check_rebuilt(self.part, self.part)
        self.assertEqual(result["symmetryMm"], 0)
        self.assertEqual(result["selfIntersections"], 0)

    def test_open_or_collapsed_shell(self):
        with self.assertRaises(ValueError):
            fill.check_rebuilt(self.part, (self.points, self.faces[:-1]))
        collapsed = self.points.copy()
        collapsed[1] = collapsed[0]
        with self.assertRaises(ValueError):
            fill.check_rebuilt(self.part, (collapsed, self.faces))

    def test_guided_surface_uses_relative_depth_and_rejects_missing_pixels(self):
        unit = np.vstack((np.eye(3), -np.eye(3)))
        y, x = np.indices((414, 414))
        depth = np.cos(x / 7) + np.sin(y / 3) + 75
        reference = np.sin(x / 9) + np.cos(y / 4)
        mask = np.ones_like(depth, bool)
        positions = fill.guided_surface(unit, depth, reference, mask, 1.6)
        scaled = fill.guided_surface(unit, depth, reference * 2, mask, 1.6)
        np.testing.assert_allclose(positions, scaled)
        self.assertAlmostEqual(positions[3, 2] - positions[0, 2], 8)
        mask[214, 171] = False
        with self.assertRaises(ValueError):
            fill.guided_surface(unit, depth, reference, mask, 1.6)

    def test_rear_guard_limits_both_fill_and_cut(self):
        depth = np.full((414, 414), 78.0)
        lower, upper = fill.protected_bounds(depth, np.zeros_like(depth), 1.25)
        for row in (200, 210):
            self.assertLess(lower[row, 161], 30)
            self.assertGreater(upper[row, 161], 100)
        self.assertAlmostEqual(upper[207, 170] - lower[207, 170], 0.36, places=5)
        with self.assertRaises(ValueError):
            fill.run(None, None, None, protect_rear=True)

    def test_round_rim_preserves_peak_and_tapers_before_root(self):
        x = np.array([134.4, 139.0, 145.0, 159.0])
        y = np.full_like(x, 209.0)
        depth = np.full((414, 414), 93.0)
        target, weight = fill.rounded_rim_profile(depth, x, y)
        self.assertAlmostEqual(target[0], 93)
        self.assertTrue(np.all(np.diff(target) < 0))
        np.testing.assert_allclose(weight, [0, 1, 1, 0])
        with self.assertRaises(ValueError):
            fill.run(None, None, None, round_rim=True, smooth_rim=True)

    def test_rear_direction_ignores_positive_scale_and_bias(self):
        y, x = np.indices((260, 120), dtype=float)
        depth = x + 2 * y
        mask = x > 62
        depth[~mask] = np.nan
        stats = fill.rear_directions((depth, depth * 5 + 20, -depth), mask)
        np.testing.assert_allclose(stats["cosine"], [1, -1])
        with self.assertRaises(ValueError):
            fill.rear_directions((depth, depth), ~mask)
        with self.assertRaises(ValueError):
            fill.run(None, None, None, rear_blend=True)

    def test_lobule_edges_require_interior_rising_boundary(self):
        depth = np.zeros((414, 414))
        with self.assertRaises(ValueError):
            fill.lobule_edges(depth)
        depth[:, 145:] = 2
        np.testing.assert_array_equal(fill.lobule_edges(depth), np.full(45, 144.5))
        depth[230, 175] = np.nan
        with self.assertRaises(ValueError):
            fill.lobule_edges(depth)
        with self.assertRaises(ValueError):
            fill.run(None, None, None, lobule_fit=True)

    def test_air_layers_separate_skin_folds_from_first_gap(self):
        hits = np.array([90, 72, 86, 89, -2, 73])
        self.assertEqual(fill.air_layers(hits), [[72, 73], [86, 89]])
        self.assertEqual(fill.air_layers(np.array([80])), [])
        for values in ([72, 73], [np.nan, 90]):
            with self.assertRaises(ValueError):
                fill.air_layers(np.array(values))

    def test_rim_ripple_ignores_constant_slope(self):
        y, x = np.indices((250, 180))
        self.assertEqual(fill.rim_ripple(3 * x + y), 0)
        self.assertEqual(fill.rim_ripple(y * y), 2)
        with self.assertRaises(ValueError):
            fill.rim_ripple(y[:200])
        with self.assertRaises(ValueError):
            fill.run(None, None, None, smooth_rim=True)

    def test_extended_rim_distinguishes_translation_from_kink(self):
        ref = np.zeros((260, 180))
        ref[:, 130:] = 1
        shifted = np.roll(ref, 3, axis=1)
        kink = ref.copy()
        kink[180:185] = shifted[180:185]
        mask = np.ones_like(ref, bool)
        metrics = fill.rim_curve((ref, shifted, kink), mask)
        self.assertEqual(metrics["meanErrorPx"], [3, 0.2])
        self.assertEqual(metrics["meanSlopeError"][0], 0)
        self.assertGreater(metrics["meanSlopeError"][1], 0)
        mask[180, 135] = False
        with self.assertRaises(ValueError):
            fill.rim_curve((ref, kink), mask)
        with self.assertRaises(ValueError):
            fill.run(None, None, None, extend_rim=True)

    def test_rim_fit_keeps_symmetry_and_leaves_root_fixed(self):
        points = np.array([[-0.092, 0, 0], [0.092, 0, 0], [0.066, 0, 0]])
        camera = (
            np.array([137.0, 210.0, 0.0]),
            np.array([[0.0, 0, 1], [0, 1, 0], [-1, 0, 0]]),
        )
        with patch.object(fill.ear.review, "camera", return_value=camera):
            result = fill.shape_rim(points, None)
        np.testing.assert_array_equal(result[2], points[2])
        np.testing.assert_array_equal(result[1], result[0] * [-1, 1, 1])
        self.assertAlmostEqual(result[0, 2], -0.007)
        with self.assertRaises(ValueError):
            fill.run(None, None, None, rim_fit=True)

    def test_rim_profile_separates_edge_peak_and_clipped_width(self):
        row = np.array([0.0, 1.0, 8.0, 9.8, 10.0, 9.7, 6.0])
        expected = {"edgePx": 1.5, "peakPx": 4, "topWidthPx": 3}
        self.assertEqual(fill.rim_profile(row), expected)
        self.assertEqual(fill.rim_profile(3 * row + 8), expected)
        self.assertIsNone(fill.rim_profile(row[:-1])["topWidthPx"])
        self.assertIsNone(fill.rim_profile(np.ones(7)))
        depth = np.zeros((240, 180))
        depth[:, 112:119] = row
        mask = np.ones_like(depth, bool)
        mask[195, 113] = False
        rows = fill.rim_sections([depth], mask)
        self.assertIsNone(rows[0]["profiles"])
        self.assertEqual(rows[1]["profiles"][0]["edgePx"], 113.5)

    def test_crest_fit_moves_both_bounds_without_thinning_skin(self):
        depth = np.full((414, 414), 78.0)
        args = depth, np.zeros_like(depth), 1.25
        lo, hi = fill.protected_bounds(*args, protect_front=True)
        a, b = fill.protected_bounds(*args, protect_front=True, crest_fit=True)
        np.testing.assert_allclose(b - a, hi - lo)
        self.assertAlmostEqual(a[205, 169] - lo[205, 169], 1.5)
        self.assertEqual(a[240, 169], lo[240, 169])
        with self.assertRaises(ValueError):
            fill.run(None, None, None, crest_fit=True)

    def test_front_guard_preserves_rear_limits_and_central_window(self):
        depth = np.full((414, 414), 78.0)
        args = depth, np.zeros_like(depth), 1.25
        lower, upper = fill.protected_bounds(*args)
        lo, hi = fill.protected_bounds(*args, protect_front=True)
        self.assertTrue(np.all((lo <= lower) & (hi >= upper)))
        for row, col in [(198, 169), (227, 170), (213, 178)]:
            self.assertLessEqual(lo[row, col], 26)
            self.assertGreaterEqual(hi[row, col], 110)
        self.assertEqual(lo[212, 168], lower[212, 168])
        self.assertEqual(hi[212, 168], upper[212, 168])
        with self.assertRaises(ValueError):
            fill.run(None, None, None, protect_front=True)

    def test_continuous_envelope_is_ordered_and_tapers(self):
        y, x = np.indices((414, 414))
        depth = 75 + np.cos(x / 7) + np.sin(y / 3)
        reference = np.sin(x / 9) + np.cos(y / 4)
        mask = np.ones_like(depth, bool)
        lower, upper = fill.continuous_bounds(depth, reference, mask, 0.75)
        self.assertTrue(np.all(lower < upper))
        self.assertAlmostEqual(upper[212, 170] - lower[212, 170], 0.146)
        self.assertGreater(upper[174, 145] - lower[174, 145], 30)
        mask[200, 160] = False
        with self.assertRaises(ValueError):
            fill.continuous_bounds(depth, reference, mask, 0.75)
        with self.assertRaises(ValueError):
            fill.run(None, None, None, continuous=True, blend=True, guided_gain=1)

    def test_cap_preserves_back_and_boundary(self):
        screen = np.array(
            [[171.0, 214.0, 72.0], [171.0, 214.0, 72.0], [180.0, 214.0, 72.0]]
        )
        unit = np.array([[-1.0, 0, 0], [1.0, 0, 0], [-1.0, 0, 0]])
        result = fill.blend_cap(screen, unit, np.eye(3), 79)
        np.testing.assert_allclose(result[:, 2], [79, 72, 72])
        np.testing.assert_array_equal(result[:, :2], screen[:, :2])

    def test_band_boundaries_count_each_jump_once(self):
        steps = {
            "visibilityJumps": [
                {"row": row, "deltaMm": gap}
                for row, gap in [
                    (189, 4),
                    (190, 4),
                    (204, -5),
                    (205, 4),
                    (222, 3),
                    (223, 5),
                    (239, 4),
                    (240, 9),
                ]
            ]
        }
        self.assertEqual(fill.band_counts(steps), {"upper": 2, "middle": 1, "lower": 2})
        with self.assertRaises(ValueError):
            fill.run(None, None, None, boundaries=True)

    def test_mixed_options_are_explicit(self):
        with self.assertRaises(ValueError):
            fill.run(None, None, None, blend=True)
        with self.assertRaises(ValueError):
            fill.run(None, None, None, height=79, guided_gain=1)

    def test_pocket_metrics_use_fixed_window(self):
        steps = {
            "visibilityJumps": [
                {"row": 214, "x": 171, "deltaMm": -4},
                {"row": 210, "x": 150, "deltaMm": 8},
            ]
        }
        self.assertEqual(
            fill.pocket_metrics(steps), {"count": 1, "maxGapMm": 4, "over3mm": 1}
        )

    def test_height_checked_before_reading_project(self):
        for height in (74, 81, np.nan):
            with self.assertRaises(ValueError):
                fill.run(None, None, None, height)
