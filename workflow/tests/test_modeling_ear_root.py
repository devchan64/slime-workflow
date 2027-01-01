import unittest

import numpy as np

from scripts.review_ear_root import pixels, support


class EarRootTests(unittest.TestCase):
    def test_each_view_votes_once_and_outside_has_no_support(self):
        views = [
            {
                "slot": i,
                "yaw": i * 45,
                "elevation": 0,
                "scale": 4.3,
                "offsetX": 0,
                "offsetY": 0,
            }
            for i in range(8)
        ]
        points = np.array([[72, 814, -22], [2000, 3000, -22]], float)
        masks = np.ones((8, 414, 414), bool)
        np.testing.assert_array_equal(support(points, views, masks), [8, 0])
        x, y, _ = np.rint(pixels(points[:1], 6, views[6])[0]).astype(int)
        masks[6, y, x] = False
        np.testing.assert_array_equal(support(points, views, masks), [7, 0])
        with self.assertRaises(ValueError):
            support(points, views[::-1], masks)

    def test_rear_crossing_skips_ambiguous_sections(self):
        from scripts.ear_root_sections import rear_crossing

        rim = np.array([[[1, 0, -2], [3, 2, -6]], [[1, 0, 2], [3, 2, 6]]], float)
        np.testing.assert_allclose(rear_crossing(rim, 1), [2, 1, -4])
        self.assertIsNone(rear_crossing(rim, 3))
        self.assertIsNone(rear_crossing(np.repeat(rim, 2, axis=0), 1))

    def test_curve_crossing_and_nearest_layer(self):
        from scripts.ear_section_probe import crosses_scalp, depth_at

        layers = np.array([[[0, 0], [2, 2]], [[0, 2], [2, 0]]], float)
        np.testing.assert_allclose(
            depth_at(layers, np.array([0.5, 1.0, 3.0])), [1.5, 1.0, -np.inf]
        )
        self.assertTrue(crosses_scalp(np.array([[0, 1], [2, 1]]), layers))
        self.assertFalse(crosses_scalp(np.array([[0, 0], [-1, 0]]), layers))

    def test_strip_reuses_original_boundary_in_both_directions(self):
        from scripts.ear_root_strip import connect
        from workflow.domains.modeling_studio.surface import edge_table

        points = np.array([[0, 0, 0], [0, 1, 0], [-1, 0, 0]], float)
        grid = np.array([[[0, 0, 0], [1, 0, 0]], [[0, 1, 0], [1, 1, 0]]]) * 1000
        for face in ([[0, 1, 2]], [[1, 0, 2]]):
            vertices, triangles = connect(
                points, np.array(face), np.array([0, 1]), grid
            )
            np.testing.assert_array_equal(vertices[:3], points)
            self.assertEqual(len(vertices), 5)
            _, counts, wrong = edge_table(np.vstack([face, triangles]))
            self.assertEqual(wrong, 0)
            self.assertEqual((counts == 2).sum(), 2)

    def test_rear_contour_comparison_uses_common_pixels(self):
        from scripts.ear_rear_contours import compare

        reference = np.array([0.0, 2.0, 6.0])
        valid = np.ones(3, bool)
        result = compare(
            reference, valid, np.array([2.0, 6.0, 8.0]), np.array([1.0, 2.0, np.nan])
        )
        self.assertEqual(result["common"], 2)
        self.assertEqual(result["before"]["levelMae"], 1.5)
        self.assertEqual(result["after"]["levelMae"], 0)
        with self.assertRaises(ValueError):
            compare(reference, ~valid, reference, reference)

    def test_rejoin_rejects_invalid_revision_and_source(self):
        from scripts import ear_rejoin, review_ear_rejoin

        with self.assertRaises(ValueError):
            review_ear_rejoin.run(None, "../bad")
        with self.assertRaises(ValueError):
            ear_rejoin.join(b"source", b"opened")

    def test_rear_ridge_center_is_invariant_to_constant_depth_bias(self):
        from scripts.ear_rear_contours import ridge_center_error

        _, x = np.indices((414, 414))
        ref = -np.minimum(abs(x - 70), abs(x - 343)).astype(float)
        valid = np.ones_like(ref, bool)
        self.assertAlmostEqual(ridge_center_error(ref, valid, ref + 8), 0)
        self.assertAlmostEqual(
            ridge_center_error(ref, valid, np.roll(ref, 3, axis=1)), 3
        )
        with self.assertRaises(ValueError):
            ridge_center_error(ref, ~valid, ref)

    def test_fold_keeps_seam_and_preserves_reflection(self):
        from scripts.ear_rear_contours import refine_fold

        points = (
            np.array(
                [
                    [81, 820, -40],
                    [-81, 820, -40],
                    [73, 820, -40],
                    [81, 860, -40],
                    [84, 822, -39],
                ],
                dtype=np.float32,
            )
            / 1000
        )
        adjusted = refine_fold(points, np.arange(4), 0.5, 3, 0.5)
        np.testing.assert_array_equal(adjusted[2:], points[2:])
        np.testing.assert_array_equal(adjusted[0] * [-1, 1, 1], adjusted[1])
        self.assertGreater(adjusted[0, 0], points[0, 0])
        self.assertGreater(adjusted[0, 2], points[0, 2])

    def test_ear_placement_mirrors_pivot_and_rotation(self):
        from scipy.spatial.transform import Rotation

        from scripts.stage_ear_placement import placement

        mirror = np.array([-1, 1, 1])
        pivot = np.array([0.07, 0.81, -0.02])
        point = np.array([0.01, 0.02, -0.005])

        def moved(sign, reflection):
            pose = placement(sign, pivot * reflection, [3, -2, 1], [10, 7, -5])
            return (
                Rotation.from_quat(pose["rotation"]).apply(point * reflection)
                + pose["translation"]
            )

        np.testing.assert_allclose(moved(1, 1) * mirror, moved(-1, mirror), atol=1e-10)

    def test_seam_contact_keeps_distinct_mesh_and_catches_overlap(self):
        from scripts.benchmark_ear_placement import seam_hits

        base = np.array(
            [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
        )
        faces = np.array([[0, 1, 3], [1, 2, 3], [2, 0, 3]])
        panel = base[:3].copy()
        self.assertEqual(seam_hits((base, faces), panel, np.array([[0, 2, 1]])), 0)
        np.testing.assert_array_equal(panel, base[:3])
        self.assertGreater(
            seam_hits((base, faces), panel + [0.0, 0.0, 0.2], np.array([[0, 2, 1]])), 0
        )

    @staticmethod
    def open_ear_patch():

        points = (
            np.array(
                [
                    [80, 800, -42],
                    [90, 820, -43],
                    [80, 840, -42],
                    [70, 820, -43],
                    [82, 820, -38],
                ],
                float,
            )
            * 0.001
        )
        faces = np.array([[i, (i + 1) % 4, 4] for i in range(4)])
        return points, faces

    def test_fair_locks_open_boundary(self):
        from scripts.ear_surface_fair import fair

        points, faces = self.open_ear_patch()
        original = points.copy()
        result = fair(points, faces, 0.2, 0.45)
        np.testing.assert_array_equal(original, points)
        np.testing.assert_array_equal(original[:4], result[:4])
        self.assertTrue(np.isfinite(result).all())
        self.assertGreater(np.linalg.norm(result[4] - original[4]), 0)

    def test_fair_rejects_wrong_source(self):
        from scripts.review_ear_spread import edit

        with self.assertRaisesRegex(ValueError, "독립 귀 기준본"):
            edit(b"wrong", {}, fair=True)

    def test_ear_spread_locks_open_boundary(self):
        from scripts.ear_spread import spread

        points, faces = self.open_ear_patch()
        result = spread(points, faces, 0.6, 3.5, 2.5)
        np.testing.assert_array_equal(points[:4], result[:4])
        self.assertGreater(result[4, 0], points[4, 0])
        mirror = np.array([-1, 1, 1])
        np.testing.assert_allclose(
            result * mirror, spread(points * mirror, faces[:, ::-1], 0.6, 3.5, 2.5)
        )

    def test_history_excludes_occlusion_and_records_coverage(self):
        from scripts.compare_ear_history import measure

        full = np.ones((5, 5), bool)
        partial = full.copy()
        partial[0] = False
        depth = full.astype(float)
        depth[0] = 80
        frames = [(depth, full, None), (depth + 1, partial, None)]
        result = measure(frames, np.zeros_like(depth), [full, partial])
        self.assertEqual(
            result,
            {
                "count": 20,
                "visible": [25, 20],
                "maeMm": [1.0, 2.0],
                "biasMm": [1.0, 2.0],
                "centeredMaeMm": [0.0, 0.0],
            },
        )
        self.assertNotIn("maeMm", measure(frames, depth, [full, ~full]))

    def test_history_ripple_ignores_missing_background(self):
        from scripts.compare_ear_history import ripple

        depth = np.full((32, 32), 12.0)
        depth[:6] = np.nan
        mask = np.isfinite(depth)
        np.testing.assert_allclose(ripple(depth, mask)[mask], 0, atol=1e-10)

    def test_profile_rejects_wrong_split_model(self):
        from scripts import ear_donor_profile, ear_oblique_fit, ear_rear_arc
        from scripts.review_ear_spread import edit

        for tool in (ear_donor_profile, ear_rear_arc, ear_oblique_fit):
            with self.assertRaisesRegex(ValueError, "독립 귀 기준본"):
                edit(b"wrong", {}, profile=(tool, []))

    def test_arc_protects_rim_and_inner_surface(self):
        from scripts.ear_rear_arc import weights

        points, faces = self.open_ear_patch()
        weight = weights(points, faces)
        np.testing.assert_array_equal(weight[:4], 0)
        self.assertGreater(weight[4], 0)
        points[4, 2] = -0.024
        np.testing.assert_array_equal(weights(points, faces), 0)

    def test_oblique_fit_preserves_cut_boundary(self):
        from scripts import ear_oblique_fit

        points, faces = self.open_ear_patch()
        original = points.copy()
        result = ear_oblique_fit.restore(points, faces, **ear_oblique_fit.PARAMS)
        np.testing.assert_array_equal(points, original)
        np.testing.assert_array_equal(result[:4], original[:4])
        self.assertTrue(np.isfinite(result).all())
        self.assertGreater(np.linalg.norm(result[4] - original[4]), 0)
