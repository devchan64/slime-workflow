import unittest

import numpy as np

from scripts import head_ear_balance as balance
from scripts import head_ear_tradeoff as tradeoff


class BalanceTests(unittest.TestCase):
    def test_altitude_and_degenerate(self):
        points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.1, 0.0]])
        faces = np.array([[0, 1, 2]])
        self.assertAlmostEqual(balance.altitude_scale(points, faces)[2], 0.1)
        with self.assertRaises(ValueError):
            balance.altitude_scale(points * 0, faces)

    def test_crease_softens(self):
        p = (
            np.array(
                [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [1.0, -1.0, 0.0]]
            )
            * 0.001
        )
        q = p.copy()
        q[3, 2] = 0.001
        f = np.array([[0, 1, 2], [1, 0, 3]])
        out = balance.relax(p, q, f)
        self.assertLess(
            tradeoff.surface.angles(out, f)["max"], tradeoff.surface.angles(q, f)["max"]
        )
        with self.assertRaises(ValueError):
            balance.build(b"bad", 4)

    def test_front_regression_not_hidden_by_mean(self):
        base = {"p95": 14, "over90": 0, "over45": 2, "maePx": 2, "iou": [0.98, 0.92]}
        candidate = {
            "p95": 14,
            "over90": 0,
            "over45": 0,
            "maePx": 1,
            "iou": [0.97, 0.96],
        }
        self.assertEqual(tradeoff.regressions(base, candidate), ["iou[0]"])

    def test_front_offsets_direction_and_support(self):
        from scripts.head_ear_front import front_offsets

        source = np.zeros((48, 48), bool)
        source[8:40, 12:36] = True
        reference = source.copy()
        reference[8:40, 36:38] = True
        points = np.array([[0.085, 0.81, 0], [0.065, 0.81, 0]])
        origin = np.array([-50.0, 834.0, 0.0])
        axes = np.diag([1.0, -1.0, 1.0])
        shift = front_offsets(points, origin, axes, reference, source)
        self.assertGreater(shift[0, 0], 0)
        np.testing.assert_array_equal(shift[1], 0.0)
        np.testing.assert_array_equal(
            front_offsets(points, origin, axes, source, source), 0.0
        )
        with self.assertRaises(ValueError):
            front_offsets(points, origin, axes, source[:5], source)

    def test_posterior_depth_preserves_plane(self):
        from scripts import head_ear_posterior as rear

        points = (
            np.array(
                [[0.0, 0.0, 1.0], [1.0, 0.0, 1.0], [0.0, 1.0, 1.0], [1.0, 1.0, 1.0]]
            )
            * 0.001
        )
        faces = np.array([[0, 1, 2], [1, 3, 2]])
        np.testing.assert_allclose(
            rear.fit_depth(points, faces, np.ones(4), 1.5), points
        )
        with self.assertRaises(ValueError):
            rear.target_normals(points * 0, faces, 1.5)
        with self.assertRaises(ValueError):
            rear.build(b"other", [])

    def test_posterior_linear_sections(self):
        from scripts import head_ear_posterior as rear

        points = (
            np.array(
                [
                    [75.0, 800.0, -45.0],
                    [95.0, 800.0, -45.0],
                    [75.0, 835.0, -40.0],
                    [95.0, 835.0, -40.0],
                ]
            )
            * 0.001
        )
        faces = np.array([[0, 1, 2], [1, 3, 2]])
        report = rear.roughness(points, faces)
        self.assertEqual(report["sections"], 11)
        self.assertAlmostEqual(report["maxMm"], 0)

    def test_spacing_preserves_short_edges_after_relaxation(self):
        from unittest.mock import patch

        from scripts import head_ear_posterior as rear

        points = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]]) * 0.001
        proposed = points.copy()
        proposed[1] = points[0]
        with patch.object(rear, "relax", return_value=proposed):
            result = rear.guard_spacing(points, points.copy(), np.array([[0, 1, 2]]))
        self.assertGreaterEqual(np.linalg.norm(result[0] - result[1]), 0.00035)

    def test_concha_raises_ridge_and_protects_outer_rim(self):
        from scripts import head_concha

        points = (
            np.array(
                [
                    [76.0, 811.0, -28.0],
                    [70.0, 811.0, -21.0],
                    [93.0, 811.0, -35.0],
                    [66.0, 815.0, 0.0],
                ]
            )
            * 0.001
        )
        mirror = np.array([-1.0, 1.0, 1.0])
        moved = head_concha.relief(points, 4)
        self.assertGreater(moved[0, 0], points[0, 0])
        self.assertLess(moved[1, 0], points[1, 0])
        np.testing.assert_array_equal(moved[2:], points[2:])
        np.testing.assert_array_equal(moved[:, 1:], points[:, 1:])
        np.testing.assert_allclose(
            head_concha.relief(points * mirror, 4), moved * mirror
        )
        with self.assertRaises(ValueError):
            head_concha.build(b"invalid", 4)

    def test_base_retains_symmetry_and_limits(self):
        from scripts import head_concha_base as base

        p = (
            np.array([[72.0, 810.0, -15.0], [72.0, 810.0, -10.0], [90.0, 810.0, -35.0]])
            * 0.001
        )
        moved = base.relief(p, 4)
        self.assertLess(moved[0, 0], p[0, 0])
        self.assertGreater(moved[1, 0], p[1, 0])
        np.testing.assert_array_equal(moved[2], p[2])
        np.testing.assert_allclose(base.relief(p * base.MIRROR, 4), moved * base.MIRROR)
        with self.assertRaises(ValueError):
            base.relief(p, 6)

    def test_shadow_positions_are_reported_in_original_pixels(self):
        from unittest.mock import patch

        from scripts import head_ear_surface_review as review

        image = np.full((1830, 1200, 3), 200, np.uint8)
        image[:, [220, 823, 1129]] = 0
        with patch.object(
            review.material.blink.ear.review,
            "camera",
            return_value=(
                np.array([201, 1480, 0]),
                np.array([[0, 0, 1.55], [0, -1.55, 0], [-1, 0, 0]]),
            ),
        ):
            row = review.concha_shadow(image, [])
        self.assertAlmostEqual(row["keyMAEPx"], 1)
        self.assertAlmostEqual(row["fillMAEPx"], 3)
        self.assertAlmostEqual(row["lightShiftPx"], 2)

    def test_tragus_measures_local_prominence_and_protects_face(self):
        from scripts import head_tragus as tragus

        rows = np.full((len(tragus.HEIGHTS), len(tragus.SAMPLES)), 68.0)
        rows[:, tragus.SAMPLES == -10] = 73
        rows[:, tragus.SAMPLES == 6] = 90
        peaks = tragus.prominence(rows)
        np.testing.assert_allclose(peaks, 5)
        points = (
            np.array(
                [
                    [73.0, 811.0, -10.0],
                    [68.0, 811.0, -3.0],
                    [90.0, 811.0, -35.0],
                    [72.0, 760.0, -10.0],
                ]
            )
            * 0.001
        )
        result = tragus.relief(points, peaks, 3)
        self.assertAlmostEqual(result[0, 0], 0.070)
        np.testing.assert_array_equal(result[1:], points[1:])
        np.testing.assert_allclose(
            tragus.relief(points * tragus.MIRROR, peaks, 3), result * tragus.MIRROR
        )
        np.testing.assert_array_equal(tragus.relief(points, peaks * 0, 3), points)
        with self.assertRaises(ValueError):
            tragus.build(b"wrong", 3)
