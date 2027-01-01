import unittest

import numpy as np

from scripts import head_fold_review as fold


class FoldReviewTests(unittest.TestCase):
    def test_central_cut_and_fill_overlap_without_extending_to_rim(self):
        depth = np.full((414, 414), 85.0)
        floor, top, limit = fold.envelope(depth)
        self.assertTrue(np.all(top[fold.WINDOW] > floor[fold.WINDOW]))
        self.assertGreater(top[210, 171], limit[210, 171])
        self.assertLess(top[242, 153], limit[242, 153])
        self.assertGreater(limit[242, 153], depth[242, 153])

    def test_taper_separates_outer_surfaces_and_overlaps_inside(self):
        depth = np.full((414, 414), 85.0)
        bottom, top, clip = fold.envelope(depth, taper=True)
        self.assertTrue(np.all(top[fold.WINDOW] > bottom[fold.WINDOW]))
        self.assertGreater(top[210, 171], clip[210, 171])
        self.assertLess(top[210, 150], depth[210, 150])
        self.assertGreater(clip[210, 150], depth[210, 150])
        self.assertEqual(fold.seam_roughness(depth), [0, 0])
        depth[:, 153] += 1
        left, right = fold.seam_roughness(depth)
        self.assertGreater(left, 0)
        self.assertEqual(right, 0)

    def test_invalid_depth_is_rejected(self):
        with self.assertRaises(ValueError):
            fold.envelope(np.full((414, 414), np.nan))

    def test_opening_across_zero_and_reversed_edges(self):
        chain = np.array([[1, 1], [-1, 1], [-1, -1], [1, -1]])
        for points in (chain, chain[::-1]):
            angles = fold.opening_angles(points[:-1], points[1:], (0, 0))
            np.testing.assert_allclose(angles, [[0, 45], [315, 360]])
        np.testing.assert_allclose(
            fold.opening_angles(-chain[:-1], -chain[1:], (0, 0)), [[135, 225]]
        )

    def test_closed_section_and_boundary_point(self):
        ring = np.array([[1, 1], [-1, 1], [-1, -1], [1, -1], [1, 1]])
        self.assertEqual(fold.opening_angles(ring[:-1], ring[1:], (0, 0)), [])
        with self.assertRaises(ValueError):
            fold.opening_angles(ring[:-1], ring[1:], (0, 1))

    def test_guided_shift_leaves_fold_samples_and_lobule_fixed(self):
        y, x = np.indices((414, 414))
        depth = 80 + np.sin(x / 5)
        reference = depth + np.cos(y / 3)
        mask = np.ones_like(depth, dtype=bool)
        shift = fold.guided_shift(depth, reference - depth, mask)
        self.assertTrue(np.any(shift))
        self.assertFalse(shift[:, :166].any())
        self.assertFalse(shift[242:].any())
        mask[200, 177] = False
        with self.assertRaises(ValueError):
            fold.guided_shift(depth, reference - depth, mask)

    def test_regional_shift_is_local_to_tragus_and_lobule(self):
        y, x = np.indices((414, 414))
        depth = 80 + np.sin(x / 5)
        reference = depth + np.cos(y / 3)
        mask = np.ones_like(depth, dtype=bool)
        base = fold.guided_shift(depth, reference - depth, mask)
        local = fold.guided_shift(depth, reference - depth, mask, regional=True)
        self.assertNotEqual(local[225, 184], base[225, 184])
        self.assertNotEqual(local[252, 180], base[252, 180])
        np.testing.assert_array_equal(local[:, :166], base[:, :166])
        np.testing.assert_array_equal(local[:209], base[:209])
        mask[252, 180] = False
        with self.assertRaises(ValueError):
            fold.guided_shift(depth, reference - depth, mask, regional=True)

    def test_crest_compression_preserves_layer_order_and_low_surface(self):
        depth = np.linspace(70, 96, 261)
        result = depth - fold.crest_drop(160, 205, depth)
        np.testing.assert_array_equal(result[depth <= 85], depth[depth <= 85])
        self.assertTrue(np.all(np.diff(result) > 0))
        self.assertLess(result[-1], depth[-1])
        for x, y in ((148, 205), (170, 205), (160, 177), (160, 224)):
            np.testing.assert_array_equal(fold.crest_drop(x, y, depth), 0)

    def test_fixed_contours_distinguish_percentile_drift_from_shape_change(self):
        depth = np.tile(np.arange(200, dtype=float), (60, 1))
        mask = np.ones_like(depth, dtype=bool)
        after = depth.copy()
        after[:, :14] *= 0.5
        report = fold.fixed_contours(depth, depth, after, mask)
        self.assertGreater(report["adaptiveChanges"], 0)
        self.assertEqual(report["fixedChanges"], 0)
        self.assertEqual(report["distancePx"], [0, 0])
        after[20:35, 65:140] += 12
        report = fold.fixed_contours(depth, depth, after, mask)
        self.assertGreater(report["fixedChanges"], 0)
        self.assertGreater(report["distancePx"][1], 0)

    def test_profile_fit_locks_ends_and_limits_compression(self):
        depth = np.full((414, 414), 90.0)
        target = depth.copy()
        target[182:191] -= 12
        rows, curve = fold.fit_profile(depth, target)
        np.testing.assert_array_equal(rows, np.arange(175, 199))
        np.testing.assert_array_equal(curve[[0, 1, -2, -1]], 0)
        self.assertGreater(curve.max(), 0)
        self.assertLessEqual(curve.max(), 0.8)
        self.assertGreaterEqual(curve.min(), 0)

    def test_profile_rejects_occluded_reference(self):
        y, x = np.indices((414, 414))
        mask = np.ones_like(x, dtype=bool)
        mask[180, 153] = False
        with self.assertRaises(ValueError):
            fold.profile_target(x, y, mask)

    def test_mirrored_skin_keeps_crossing_faces(self):
        points = np.array([[-1.0, 0, 0], [1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
        faces = np.array([[0, 1, 2], [1, 0, 3], [0, 2, 3], [1, 3, 2]])
        result, triangles = fold.mirror_skin(points, faces)
        self.assertEqual(len(result), 4)
        self.assertEqual(len(triangles), 4)
        self.assertEqual(set(map(tuple, result)), set(map(tuple, points)))
        fold.ear.check_shell(result, triangles)

    def test_edge_width_excludes_clipped_peaks(self):
        self.assertIsNone(fold.falling_edge(np.array([3.0, 2.0, 1.0])))
        self.assertEqual(
            fold.falling_edge(np.array([0.0, 1.0, 2.0, 1.0, 0.0])), (2, 2.0)
        )
