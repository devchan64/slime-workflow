import unittest
from unittest.mock import patch

import numpy as np

from scripts import head_rounded_skin as skin


class RoundedSkinTests(unittest.TestCase):
    def test_ridges_move_apart_and_deep_skin_is_locked(self):
        x = np.array([135.0, 160.0, 160.0, 160.0])
        y = np.array([210.0, 205.0, 205.0, 300.0])
        z = np.array([90.0, 90.0, 60.0, 90.0])
        offsets = skin.ridge_offset(x, y, z)
        self.assertLess(offsets[0], 0)
        self.assertGreater(offsets[1], 8)
        np.testing.assert_array_equal(offsets[2:], 0)

    def test_alignment_preserves_width_height_and_mirror_pair(self):
        points = np.array([[-0.09, 0.205, 0.16], [0.09, 0.205, 0.16]])
        faces = np.empty((0, 3), dtype=int)
        axes = np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]])
        camera = np.zeros(3), axes
        with patch.object(skin.ear.review, "camera", return_value=camera):
            result, unchanged = skin.align_ridges((points, faces), None)
        self.assertIs(unchanged, faces)
        np.testing.assert_array_equal(result[:, :2], points[:, :2])
        self.assertEqual(result[0, 2], result[1, 2])
        self.assertGreater(result[0, 2], points[0, 2])

    def test_fair_patch_preserves_fixed_ring_and_reduces_small_fold(self):
        points = (
            np.array([[0, 0, 1], [1, 0, 0], [0, 1, 0], [-1, 0, 0], [0, -1, 0]]) * 0.001
        )
        faces = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1]])
        weights = np.array([1.0, 0, 0, 0, 0])
        result = skin.fair_patch(points, faces, weights)
        np.testing.assert_array_equal(result[1:], points[1:])
        self.assertGreater(result[0, 2], 0)
        self.assertLess(result[0, 2], points[0, 2])
        self.assertEqual(points[0, 2], 0.001)
        with self.assertRaises(ValueError):
            skin.fair_patch(points, faces, -weights)
        with self.assertRaises(ValueError):
            skin.fair_patch(points, faces, weights, strength_mm2=0)

    def test_volume_restoration_keeps_fixed_boundary(self):
        points = (
            np.array(
                [[0, 0, 1], [1, 0, 0], [0, 1, 0], [-1, 0, 0], [0, -1, 0], [0, 0, -1]]
            )
            * 0.001
        )
        faces = np.array(
            [
                [0, 1, 2],
                [0, 2, 3],
                [0, 3, 4],
                [0, 4, 1],
                [5, 2, 1],
                [5, 3, 2],
                [5, 4, 3],
                [5, 1, 4],
            ]
        )
        weights = np.array([1.0, 0, 0, 0, 0, 0])
        smooth = points.copy()
        smooth[0, 2] *= 0.7
        restored = skin.restore_patch_volume(points, smooth, faces, weights)
        self.assertAlmostEqual(
            skin.patch_volume_mm3(points, faces), skin.patch_volume_mm3(restored, faces)
        )
        np.testing.assert_array_equal(restored[1:], points[1:])
        smooth[1, 0] *= 0.9
        with self.assertRaisesRegex(ValueError, "고정"):
            skin.restore_patch_volume(points, smooth, faces, weights)

    def test_fold_angles_requires_closed_surface_and_counts_each_edge_once(self):
        points = np.array([[1, 1, 1], [1, -1, -1], [-1, 1, -1], [-1, -1, 1]], float)
        faces = np.array([[0, 1, 2], [0, 3, 1], [0, 2, 3], [1, 3, 2]])
        centers, angles = skin.fold_angles(points, faces)
        self.assertEqual(centers.shape, (6, 3))
        np.testing.assert_allclose(angles, np.degrees(np.arccos(-1 / 3)))
        with self.assertRaisesRegex(ValueError, "폐곡면"):
            skin.fold_angles(points, faces[:-1])
        with self.assertRaisesRegex(ValueError, "폐곡면"):
            skin.fold_angles(points, np.tile(faces, (2, 1)))
        with self.assertRaisesRegex(ValueError, "퇴화"):
            skin.fold_angles(points * 0, faces)

    def test_arch_edge_requires_supported_rising_depth(self):
        y, _ = np.indices((414, 414))
        mask = np.ones_like(y, bool)
        depth = (y >= 173).astype(float)
        np.testing.assert_allclose(skin.arch_edge(depth, mask), 172.5)
        with self.assertRaisesRegex(ValueError, "상승"):
            skin.arch_edge(-depth, mask)
        mask[175, 160] = False
        with self.assertRaisesRegex(ValueError, "누락"):
            skin.arch_edge(depth, mask)

    def test_front_rim_edge_ignores_background_and_rejects_discontinuity(self):
        _, x = np.indices((414, 414))
        mask = x >= 66
        field = np.where(mask, (x >= 70).astype(float), np.nan)
        np.testing.assert_allclose(skin.front_rim_edge(field, mask), 69.5)
        field[190] = (x[190] >= 88).astype(float)
        with self.assertRaisesRegex(ValueError, "불연속"):
            skin.front_rim_edge(field, mask)
        mask[190, 73] = False
        with self.assertRaisesRegex(ValueError, "누락"):
            skin.front_rim_edge(field, mask)

    def test_front_anchor_tolerates_quantization_but_rejects_large_drift(self):
        _, x = np.indices((414, 414))
        mask = x >= 65
        ref = (x >= 80).astype(float)
        before = (x >= 81).astype(float)
        after = ref.copy()
        after[192] = (x[192] >= 82).astype(float)
        result = skin.protect_front_rim((ref, mask), (before, mask), (after, mask))
        self.assertEqual(result["worseRows"], 1)
        after[192] = (x[192] >= 83).astype(float)
        with self.assertRaisesRegex(ValueError, "기준 후보"):
            skin.protect_front_rim((ref, mask), (before, mask), (after, mask))
        after = (x >= 82).astype(float)
        with self.assertRaisesRegex(ValueError, "기준 후보"):
            skin.protect_front_rim((ref, mask), (before, mask), (after, mask))
        report = skin.protect_front_rim((ref, mask), (before, mask), (ref, mask))
        self.assertEqual(report["afterPx"], 0)

    def test_groove_preserves_symmetry_and_face(self):
        points = np.array(
            [
                [-0.085, 0, 0.161],
                [0.085, 0, 0.161],
                [0.061, 0, 0.161],
                [0.085, 0.1, 0.161],
            ]
        )
        camera = (np.array([0, 210, 0]), np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]]))
        with patch.object(skin.ear.review, "camera", return_value=camera):
            result, _ = skin.soften_front_groove((points, None), None)
        self.assertLess(result[1, 0], 0.085)
        self.assertAlmostEqual(result[1, 0], -result[0, 0])
        np.testing.assert_array_equal(result[2:], points[2:])

    def test_concha_root_moves_depth_layers_apart_and_locks_outline(self):
        points = np.array(
            [
                [-0.09, 0, -0.01],
                [0.09, 0, -0.01],
                [0.09, 0, -0.03],
                [0.115, 0, -0.01],
                [0.09, 0.04, -0.01],
            ]
        )
        camera = (np.array([180, 220, 0]), np.eye(3))
        with patch.object(skin.ear.review, "camera", return_value=camera):
            result, _ = skin.blend_concha_root((points, None), None)
        self.assertLess(result[1, 0], 0.09)
        self.assertGreater(result[2, 0], 0.09)
        self.assertAlmostEqual(result[1, 0], -result[0, 0])
        np.testing.assert_array_equal(result[3:], points[3:])
        with patch.object(skin.ear.review, "camera", return_value=camera):
            shallow, _ = skin.blend_concha_root((points, None), None, lock_bowl=True)
        np.testing.assert_array_equal(shallow[2:], points[2:])
        self.assertLess(shallow[1, 0], result[1, 0])
        self.assertAlmostEqual(shallow[1, 0], -shallow[0, 0])

    def test_round_concha_ignores_background_and_preserves_mirror(self):
        points = np.array([[-0.07, 0, 0], [0.07, 0, 0], [0.04, 0, 0]])
        camera = (np.array([170, 220, 0]), np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]]))
        depth = np.full((414, 414), np.nan)
        depth[215:226, 165:176] = 70
        mask = np.isfinite(depth)
        with (
            patch.object(skin.ear.review, "camera", return_value=camera),
            patch.object(skin.ear, "render", return_value=(depth, mask)),
        ):
            flat, _ = skin.round_concha((points, None), None)
            np.testing.assert_allclose(flat, points)
            depth[220, 170] = 73
            rounded, _ = skin.round_concha((points, None), None)
            self.assertLess(rounded[1, 0], points[1, 0])
            self.assertAlmostEqual(rounded[1, 0], -rounded[0, 0])
            np.testing.assert_array_equal(rounded[2], points[2])
            mask[:] = False
            with self.assertRaises(ValueError):
                skin.round_concha((points, None), None)

    def test_lower_edges_separate_width_from_translation(self):
        _, x = np.indices((414, 414))
        valid = np.ones_like(x, dtype=bool)
        field = ((x < 160) | (x >= 183)).astype(float)
        target = skin.lower_edges(field, valid)
        np.testing.assert_allclose(target[:, 0], 159.5)
        np.testing.assert_allclose(target[:, 1], 182.5)
        self.assertEqual(skin.lower_errors(target, target + 2)["widthPx"], 0)
        self.assertEqual(skin.lower_errors(target, target + [2, 0])["widthPx"], 2)
        with self.assertRaises(ValueError):
            skin.lower_edges(field * 0, valid)
        valid[236, 164] = False
        with self.assertRaises(ValueError):
            skin.lower_edges(field, valid)
