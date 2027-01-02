import unittest
import numpy as np
from workflow.domains.modeling_studio import replay_lashes as lashes, surface, topology


class UpperLashTest(unittest.TestCase):
    def test_corner_blends_back_to_original_section(self):
        rim = np.column_stack([np.linspace(20, 54, 35), np.full(35, 830), np.full(35, 60)])
        original = lashes.LashStyle(thickness=0.68, wing=2, length=0.85, curl=0.55)
        style = lashes.LashStyle(thickness=0.95, wing=2.6, length=1.17, curl=0.71)
        for closed in (0, 1):
            result, faces = lashes.corner_preserving_strip(rim, closed, 1, original, style, 0.19)
            baseline, expected = lashes.strip(rim, closed, 1, original)
            proposed, _ = lashes.strip(rim, closed, 1, style)
            np.testing.assert_array_equal(faces, expected)
            np.testing.assert_array_equal(result[-12:], baseline[-12:])
            np.testing.assert_allclose(result[:240], proposed[:240])
            roots = (result[::12] + result[11::12]) * 500
            np.testing.assert_allclose(roots, rim + [0, 0, lashes.ROOT_GAP_MM])
            short, _ = lashes.corner_preserving_strip(
                rim, closed, 1, original, style, 0.19, depth_scale=0.72
            )
            np.testing.assert_array_equal(short[:, :2], result[:, :2])
            np.testing.assert_array_equal(short[::12], result[::12])
            np.testing.assert_allclose(
                short[5:240:12, 2] - short[:240:12, 2],
                0.72 * (result[5:240:12, 2] - result[:240:12, 2]),
            )
        for fraction in (0, 1.1, np.nan):
            with self.assertRaises(ValueError):
                lashes.corner_preserving_strip(
                    rim, 0, 1, original, style, 0.19, depth_scale=fraction
                )
            with self.assertRaises(ValueError):
                lashes.corner_preserving_strip(rim, 0, 1, original, style, fraction)

    def test_foreign_topology_rejected(self):
        with self.assertRaises(ValueError):
            lashes.build(b"unverified")

    def test_mirrored_closed_strip_tracks_lid(self):
        x = np.linspace(20, 54, 56)
        curve = np.sin(np.linspace(0, np.pi, len(x)))
        rim = np.column_stack([x, 828 + 7 * curve, 70 - 0.016 * (x - 20) ** 2])
        shut = rim.copy()
        shut[:, 1] -= 9 * curve
        reflection = [-1, 1, 1]
        left, faces = lashes.strip(rim, 0, 1)
        other, mirror = lashes.strip(rim * reflection, 0, -1)
        np.testing.assert_allclose(other, left * reflection)
        np.testing.assert_array_equal(mirror, faces[:, ::-1])
        closed, _ = lashes.strip(shut, 1, 1)
        for w in [0, 0.25, 0.5, 0.75, 1]:
            points = left * (1 - w) + closed * w
            root = (points[::12] + points[11::12]) / 2
            expected = rim * (1 - w) + shut * w + [0, 0, lashes.ROOT_GAP_MM]
            np.testing.assert_allclose(root * 1000, expected)
            record = surface.surface_data(points, faces)[0]
            for key in ("boundary", "nonManifold", "badFaces", "winding"):
                self.assertEqual(record[key], 0)
            self.assertEqual(topology.self_intersections(points, faces)["count"], 0)

    def test_style_limits_and_fixed_roots(self):
        for params in (
            dict(curl=float("nan")),
            dict(length=True),
            dict(wing=8),
            dict(lid_shading=-1),
            dict(thickness=0),
        ):
            with self.assertRaises(ValueError):
                lashes.LashStyle(**params)
        rim = np.column_stack([np.arange(56.0), np.zeros((56, 2))])
        points, _ = lashes.strip(rim, 0, 1, lashes.LashStyle(length=1.2, wing=4))
        base, _ = lashes.strip(rim, 0, 1)
        np.testing.assert_array_equal(points[::12], base[::12])
        self.assertGreater(points[-7, 0], base[-7, 0])
