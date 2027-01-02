import unittest

import numpy as np

from scripts import head_ear_surface as ear
from scripts import head_ear_surface_review as review


class EarSurfaceTests(unittest.TestCase):
    def test_mirror_and_unrelated_points(self):
        points = np.array(
            [[0.074, 0.811, -0.018], [0, 0.810, 0.092], [0.082, 0.72, -0.018]]
        )
        moved = ear.widen(points, 1.65)
        self.assertGreater(np.linalg.norm(moved[0] - points[0]), 0)
        np.testing.assert_array_equal(moved[1:], points[1:])
        np.testing.assert_array_equal(
            ear.widen(points * ear.MIRROR, 1.65), moved * ear.MIRROR
        )
        with self.assertRaises(ValueError):
            ear.widen(points, 4)

    def test_hinge_angle(self):
        p = np.array(
            [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]]
        )
        report = review.angles(p, np.array([[0, 1, 2], [1, 0, 3]]))
        self.assertEqual(report["edges"], 1)
        self.assertAlmostEqual(report["max"], 90)

    def test_unknown_source(self):
        with self.assertRaises(ValueError):
            ear.build(b"other", 12)

    def test_arc_peak_and_protected_regions(self):
        from scripts import head_helix_arc as arc

        points = np.array(
            [
                [0.089, 0.819, -0.035],
                [0.079, 0.819, -0.035],
                [0.089, 0.819, -0.042],
                [0.089, 0.819, 0.035],
            ]
        )
        result = arc.round_section(points, 1)
        self.assertAlmostEqual(result[0, 2], -0.034)
        np.testing.assert_array_equal(result[1:], points[1:])
        np.testing.assert_array_equal(
            arc.round_section(points * ear.MIRROR, 1), result * ear.MIRROR
        )
        with self.assertRaises(ValueError):
            arc.round_section(points, float("nan"))
        with self.assertRaises(ValueError):
            arc.build(b"other", 1)

    def test_diffusion_preserves_boundary(self):
        from scripts import head_helix_roll as roll

        points = np.array(
            [
                [0.0, 0.0, 0.001],
                [0.001, 0.0, 0.0],
                [0.0, 0.001, 0.0],
                [-0.001, 0.0, 0.0],
                [0.0, -0.001, 0.0],
            ]
        )
        faces = np.array([[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 1]])
        weight = np.array([1.0, 0.0, 0.0, 0.0, 0.0])
        result = roll.diffuse(points, faces, weight, 0.48)
        np.testing.assert_array_equal(result[1:], points[1:])
        self.assertTrue(0 < result[0, 2] < points[0, 2])
        with self.assertRaises(ValueError):
            roll.diffuse(points, faces, weight, -1)
        with self.assertRaises(ValueError):
            roll.diffuse(points * 0, faces, weight, 0.48)
        with self.assertRaises(ValueError):
            roll.build(b"other")

    def test_lobe_bridge_protects_back_and_mirrors(self):
        from scripts import head_helix_lobe as lobe

        points = np.array(
            [
                [0.086, 0.798, -0.026],
                [0.085, 0.798, -0.036],
                [0.088, 0.83, -0.03],
                [0.071, 0.799, -0.021],
            ]
        )
        result, _ = lobe.bridge(points, 3)
        self.assertGreater(result[0, 0], points[0, 0])
        self.assertGreater(result[0, 2], points[0, 2])
        self.assertEqual(points[1, 2], result[1, 2])
        np.testing.assert_array_equal(result[2:], points[2:])
        mirrored, _ = lobe.bridge(points * ear.MIRROR, 3)
        np.testing.assert_array_equal(mirrored, result * ear.MIRROR)
        with self.assertRaises(ValueError):
            lobe.bridge(points, 5)

    def test_inner_ear_relief_and_locked_rim(self):
        from scripts import head_ear_inner

        points = np.array(
            [
                [0.077, 0.821, -0.021],
                [0.074, 0.810, -0.021],
                [0.073, 0.810, -0.014],
                [0.09, 0.81, -0.021],
                [0.077, 0.79, -0.021],
            ]
        )
        result, _ = head_ear_inner.relief(points, 3)
        np.testing.assert_array_equal(
            np.sign((result - points)[:, 0]), [1, -1, 1, 0, 0]
        )
        np.testing.assert_array_equal(result[:, 1:], points[:, 1:])
        mirrored, _ = head_ear_inner.relief(points * ear.MIRROR, 3)
        np.testing.assert_array_equal(mirrored, result * ear.MIRROR)
        with self.assertRaises(ValueError):
            head_ear_inner.relief(points, 5)
        with self.assertRaises(ValueError):
            head_ear_inner.build(b"other", 3)

    def test_ear_section_uses_visible_surface(self):
        from scripts import head_ear_fork as fork

        points = (
            np.array(
                [
                    [1.0, 0.0, 0.0],
                    [1.0, 0.0, 2.0],
                    [1.0, 2.0, 0.0],
                    [3.0, 0.0, 0.0],
                    [3.0, 0.0, 2.0],
                    [3.0, 2.0, 0.0],
                ]
            )
            * 0.001
        )
        faces = np.array([[0, 1, 2], [5, 4, 3]])
        np.testing.assert_allclose(
            fork.section(points, faces, 1, np.array([0.2, 0.8])), [3.0, 3.0]
        )
        with self.assertRaises(ValueError):
            fork.section(points, faces, 1, np.array([1.5]))
        np.testing.assert_allclose(
            fork.sections(points, faces, [0, 1], np.array([0.2, 0.8])),
            [[3.0, 3.0], [3.0, 3.0]],
        )
        with self.assertRaises(ValueError):
            fork.sections(points, faces, [1, 3], np.array([0.2]))

    def test_fork_locks_rim(self):
        from scripts import head_ear_fork as fork

        points = np.array(
            [[0.08, 0.825, -0.024], [0.072, 0.808, -0.023], [0.092, 0.825, -0.024]]
        )
        moved, _ = fork.relief(points, 2.5)
        np.testing.assert_array_equal(np.sign((moved - points)[:, 0]), [1, -1, 0])
        other, _ = fork.relief(points * ear.MIRROR, 2.5)
        np.testing.assert_array_equal(other, moved * ear.MIRROR)
        with self.assertRaises(ValueError):
            fork.build(b"other", 2.5)

    def test_ear_thickness_uses_both_extremes(self):
        from scripts import head_ear_sweep as sweep

        points = (
            np.array(
                [
                    [x, y, z]
                    for z in (-40, -37, -32)
                    for x, y in ((80, 800), (100, 800), (90, 850))
                ]
            )
            * 0.001
        )
        faces = np.arange(9).reshape(-1, 3)
        for row in sweep.thickness(points, faces):
            self.assertAlmostEqual(row["spanMm"], 8.0)
        with self.assertRaises(ValueError):
            sweep.build(b"other", 3)

    def test_helix_projection_interpolates_posterior_edge(self):
        from scripts import head_ear_tilt as tilt

        points = np.array([[0.0, 0.0], [6.0, 0.0], [4.0, 4.0]])
        faces = np.array([[0, 1, 2]])
        np.testing.assert_allclose(
            tilt.posterior_edge(points, faces, [1, 2, 3]), [1, 2, 3]
        )
        with self.assertRaises(ValueError):
            tilt.posterior_edge(points, faces, [5])
        with self.assertRaises(ValueError):
            tilt.build(b"other", 5)
