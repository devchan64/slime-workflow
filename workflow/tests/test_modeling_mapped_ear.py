import unittest

import numpy as np

from scripts import head_mapped_ear as ear


class MappedEarTests(unittest.TestCase):
    def test_section_dips_follow_sloped_baseline(self):
        screen = np.array(
            [[x, y, z] for y, z in [(0, 2), (1, 1), (4, 6)] for x in (0, 2)], float
        )
        faces = np.array([[0, 1, 2], [1, 2, 3], [2, 3, 4], [3, 4, 5]])
        self.assertEqual(
            ear.section_dips(screen, faces, [1], [0, 1, 4]),
            [{"column": 1, "row": 1, "depthMm": 2}],
        )
        for columns, rows in [([3], [0, 1, 4]), ([1], [0, 0, 4])]:
            with self.assertRaises(ValueError):
                ear.section_dips(screen, faces, columns, rows)

    def test_individual_regression_blocks_review(self):
        scores = {key: [1.0, 0.5] for key in ear.SIDE_ZONES}
        ear.check_zones(scores)
        for value in (1.01, np.nan):
            with self.assertRaises(ValueError):
                ear.check_zones(dict(scores, concha=[1.0, value]))
        scores.pop("tragus")
        with self.assertRaises(ValueError):
            ear.check_zones(scores)

    def test_relative_depth_and_local_error(self):
        y, x = np.indices((414, 414))
        depth = np.sin(x / 5) + np.cos(y / 7)
        mask = ear.region(ear.review.SIDE, np.ones_like(depth, bool))
        changed = depth.copy()
        changed[220:236, 162:169] -= 2
        scores = ear.side_errors((depth * 2, depth, changed), mask)
        self.assertAlmostEqual(scores["concha"][0], 0.0)
        self.assertGreater(scores["concha"][1], 0.1)
        with self.assertRaises(ValueError):
            ear.check_zones(scores)
        with self.assertRaises(ValueError):
            ear.side_errors((depth * 0, depth, changed), mask)

    def test_flipped_and_collapsed_faces(self):
        points = np.eye(3)
        faces = np.array([[0, 1, 2]])
        self.assertEqual(ear.minimum_cosine(points, points, faces), 1)
        self.assertAlmostEqual(ear.minimum_cosine(points, points[::-1], faces), -1)
        with self.assertRaises(ValueError):
            ear.minimum_cosine(points, points * 0, faces)

    def test_shared_midpoints_keep_closed_patch_and_area(self):
        p = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
        f = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])

        def oriented_edges(triangles):
            return sorted(
                zip(
                    triangles.ravel(),
                    np.roll(triangles, -1, axis=1).ravel(),
                    strict=True,
                )
            )

        def area(p, f):
            a, b, c = p[f].transpose(1, 0, 2)
            return np.linalg.norm(np.cross(b - a, c - a), axis=1).sum() / 2

        edges = np.array([[0, 1], [1, 2], [2, 0], [0, 3], [3, 2], [1, 3]])
        for count in range(1, 7):
            q, g = ear.split_patch(p, f, edges[:count])
            self.assertEqual(len(q), len(p) + count)
            self.assertEqual(len(g), len(f) + 2 * count)
            self.assertEqual(oriented_edges(g), oriented_edges(g[:, ::-1]))
            self.assertAlmostEqual(area(p, f), area(q, g))
        with self.assertRaises(ValueError):
            ear.split_patch(p, f[:1], edges[:1])

    def test_posterior_limit_clips_segment_at_lateral_threshold(self):
        screen = np.array([[0, 0, 0], [0, 2, 0], [8, 1, 4]], float)
        faces = np.array([[0, 1, 2]])
        self.assertAlmostEqual(ear.posterior_limit(screen, faces, 1, 2), 4)
        self.assertAlmostEqual(ear.posterior_limit(screen, faces, 1, 0), 0)
        with self.assertRaises(ValueError):
            ear.posterior_limit(screen, faces, 1, 5)

    def test_visibility_separates_occlusion_from_steep_surface(self):
        first = np.array([[0, 0, 1], [0, 0, 20], [0, 1, 11]], float)
        last = np.array([[0, 3, 1], [0, 1, 11], [0, 2, 9]], float)
        self.assertEqual(
            ear.visibility_jumps(first, last, 0, 3), [{"x": 2.0, "deltaMm": -8.0}]
        )
        self.assertEqual(
            ear.visibility_jumps(last, first, 0, 3), [{"x": 2.0, "deltaMm": -8.0}]
        )
        with self.assertRaises(ValueError):
            ear.visibility_jumps(first[1:], last[1:], 0, 3)

    def test_short_visible_segment_does_not_expose_opposite_skin(self):
        x = 174.0000000533
        y = x + 4e-10
        first = np.array([[0, 173, -76], [0, 173, 76], [0, x, 76], [0, y, 75]])
        last = np.array([[0, 175, -76], [0, x, 76], [0, y, 75], [0, 175, 75]])
        for a, b in ((first, last), (last, first)):
            self.assertEqual(ear.visibility_jumps(a, b, 173, 175), [])

    def test_rotation_limiter_keeps_unaffected_vertices(self):
        points = np.array(
            [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [2.0, 2.0, 2.0]]
        )
        step = np.zeros_like(points)
        step[2, 1] = -2
        step[3, 0] = 1
        result = ear.limit_face_rotation(points, np.array([[0, 1, 2]]), step)
        self.assertGreater(result[2, 1], 0)
        self.assertLess(result[2, 1], 1)
        self.assertEqual(result[3, 0], 3)
        self.assertEqual(step[2, 1], -2)

    def test_pocket_preserves_outer_rim_and_closes_inner_gap(self):
        x = np.array([171.0, 171.0, 171.0, 150.0])
        z = np.array([72.0, 80.0, 90.0, 75.0])
        shift = ear.pocket_shift(x, np.full(4, 214.0), z, np.zeros(4))
        self.assertAlmostEqual(shift[0] - shift[1], 8 * 0.36)
        np.testing.assert_array_equal(shift[2:], 0)

    def test_steps_use_only_horizontal_neighbors(self):
        summary = ear.step_summary(np.array([[1.0, 3.0, 1.0], [102.0, 100.0, 102.0]]))
        self.assertEqual(summary, {"p95Mm": 2.0, "maxMm": 2.0})
        for depths in (np.array([[1.0]]), np.array([[1.0, np.nan]])):
            with self.assertRaises(ValueError):
                ear.step_summary(depths)

    def test_spread_protects_inner_root_and_moves_ridges_apart(self):
        x = np.array([136, 162, 162, 162])
        shift = ear.spread_ridges(x, np.full(4, 205), np.array([91, 89, 76, 82]), -6)
        self.assertLess(shift[0], -5.9)
        self.assertAlmostEqual(shift[1], 3)
        np.testing.assert_array_equal(shift[2:], 0)
        with self.assertRaises(ValueError):
            ear.spread_ridges(x, x, x, 2)

    def test_outer_helix_requires_consistent_signed_offsets(self):
        def samples(values):
            return {"helix": [{"reference": 130, "positions": [x]} for x in values]}

        self.assertEqual(ear.helix_offsets(samples([135, 136, 137])), -6)
        self.assertEqual(ear.helix_offsets(samples([126, 125, 124])), 5)
        for values in ([], [135, None], [125, 135], [140, 140]):
            with self.assertRaises(ValueError):
                ear.helix_offsets(samples(values))

    def test_ridge_location_and_missing_peak(self):
        from unittest.mock import patch

        reference = np.zeros((414, 414))
        for sections in ear.RIDGE_SECTIONS.values():
            for y, left, right in sections:
                reference[y, (left + right) // 2] = 1
        with patch.object(ear.review, "relief", side_effect=lambda field, mask: field):
            errors = ear.ridge_errors(
                (reference, np.roll(reference, 2, axis=1), reference * 0),
                np.ones_like(reference, bool),
            )
        for offset, missing in errors.values():
            self.assertEqual(offset, 2)
            self.assertGreater(missing, offset)

    def test_upper_ridge_includes_pixels_above_crop(self):
        field = np.zeros((414, 414))
        field[171, :] = 1
        full = np.ones_like(field, dtype=bool)
        moved = np.roll(field, 4, axis=0)
        result = ear.ridge_errors(
            (field.T, field.T, moved.T), full.T, ear.UPPER_SECTIONS
        )
        self.assertEqual(result["upperHelix"], [0.0, 4.0])
        with self.assertRaises(ValueError):
            ear.ridge_errors(
                (field.T, moved.T),
                ear.region(ear.review.SIDE, full).T,
                ear.UPPER_SECTIONS,
            )

    def test_disconnected_skin_rejected_even_when_closed(self):
        points = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1]], float)
        faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])
        ear.check_shell(points, faces)
        with self.assertRaises(ValueError):
            ear.check_shell(
                np.vstack((points, points + 2)), np.vstack((faces, faces + 4))
            )
        with self.assertRaises(ValueError):
            ear.check_shell(points, faces[:-1])

    def test_mannequin_profile_rejects_other_artwork(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            inputs = root / "inputs"
            inputs.mkdir()
            (inputs / "reference.png").write_bytes(b"unrelated")
            with self.assertRaisesRegex(ValueError, "r27.1"):
                ear.inputs(root, root)

    def test_anterior_curve_requires_valid_reference(self):
        field = np.zeros((414, 414))
        field[:, 180] = 1.0
        valid = np.ones_like(field, dtype=bool)
        np.testing.assert_array_equal(ear.anterior_path(field, valid), 180)
        valid[195] = False
        with self.assertRaises(ValueError):
            ear.anterior_path(field, valid)

    def test_section_uses_nearest_surface_and_rejects_missing_rows(self):
        face = np.array([[0, 0, 0], [2, 0, 0], [0, 2, 2]], float)
        screen = np.vstack((face, face + [0, 0, 4]))
        faces = np.array([[0, 1, 2], [3, 4, 5]])
        np.testing.assert_allclose(
            ear.section_depth(screen, faces, 0.5, [0, 0.5, 1]), [4, 4.5, 5]
        )
        with self.assertRaises(ValueError):
            ear.section_depth(screen, faces, 0.5, [3])
