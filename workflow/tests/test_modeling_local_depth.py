import unittest
import numpy as np

from workflow.domains.modeling_studio import appearance, local_depth


class LocalDepthTest(unittest.TestCase):
    def setUp(self):
        self.points = np.tile(
            [[1.0, 1.0, 0.0], [8.0, 1.0, 0.0], [1.0, 8.0, 0.0]], (2, 1)
        )
        self.faces = np.arange(6).reshape(2, 3)

    def test_occlusion_ties_and_repeated_use(self):
        for moving in (0, 1):
            active = np.zeros(6, bool)
            active[self.faces[moving]] = True
            cache = local_depth.LocalProjection(self.points, self.faces, active)
            for depth in (0.0, 1.0, -1.0, 0.0):
                points = self.points.copy()
                points[active, 2] = depth
                expected = appearance.visible_triangle_samples(points, self.faces)
                actual = cache.samples(points)
                for a, b in zip(expected, actual):
                    np.testing.assert_array_equal(a, b)
                    b.fill(0)
            points[~active, 2] = 2
            with self.assertRaises(ValueError):
                cache.samples(points)

    def test_rejects_invalid_mask_and_faces(self):
        for mask in ([True] * 6, [False] * 6, [False] * 4, [0, 1] * 3):
            with self.assertRaises(ValueError):
                local_depth.LocalProjection(self.points, self.faces, mask)
        with self.assertRaises(ValueError):
            local_depth.LocalProjection(
                self.points, self.faces - 1, [True] * 3 + [False] * 3
            )


class RegionCacheTest(unittest.TestCase):
    def test_changed_depth_and_mask_are_not_reused(self):
        from workflow.domains.modeling_studio.head_review import measure_view

        mask = np.ones((32, 32), bool)
        depth = np.indices(mask.shape)[1].astype(float)
        regions = {"left": depth < 16, "right": depth >= 16}
        original = measure_view(mask, mask, 32, regions, calibrated=depth, actual=depth)
        baseline = (mask, depth, original["regions"])
        edited = depth.copy()
        edited[10:15, 21:25] += 4
        for right in (mask, depth < 28):
            expected = measure_view(
                mask, right, 32, regions, calibrated=depth, actual=edited
            )
            cached = measure_view(
                mask,
                right,
                32,
                regions,
                calibrated=depth,
                actual=edited,
                _baseline=baseline,
            )
            self.assertEqual(cached, expected)
            self.assertIsNot(cached["regions"]["left"], original["regions"]["left"])
            self.assertNotEqual(
                cached["regions"]["right"], original["regions"]["right"]
            )
