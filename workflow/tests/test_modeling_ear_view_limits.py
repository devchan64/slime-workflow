import unittest

import numpy as np

from scripts.ear_view_limits import side_ray, width_bound


class EarViewLimitsTest(unittest.TestCase):
    def test_ray_preserves_side_sample_with_small_yaw_error(self):
        origin = np.array([12.0, 20.0])
        matrix = np.array([[0.01, 0, 1.2], [0, -1.3, 0]])
        pixel = np.array([4.0, 8.0])
        start, direction = side_ray(pixel, (origin, matrix))
        for width in (0, 80, 93):
            sample = start + width * direction
            self.assertEqual(sample[0], -width)
            np.testing.assert_allclose(origin + matrix @ sample, pixel)

    def test_symmetric_bound_and_pixel_margin(self):
        ray = np.zeros(3), np.array([-1.0, 0.0, 0.0])
        view = np.array([6.0, 1.0]), np.array([[2.0, 0.0, 0.0], [0.0, 1.0, 0.0]])
        mask = np.ones((3, 10), bool)
        for margin, expected in [(0.0, 1.5), (0.5, 1.75)]:
            result = width_bound(ray, [view], [mask], margin)
            self.assertEqual(result["maxWidthMm"], expected)
            self.assertTrue(result["feasible"])
        mask[1] = False
        with self.assertRaises(ValueError):
            width_bound(ray, [view], [mask], 0)

    def test_tilt_and_singular_camera(self):
        with self.assertRaises(ValueError):
            side_ray(np.zeros(2), (np.zeros(2), np.zeros((2, 3))))
        with self.assertRaises(ValueError):
            width_bound(
                (np.zeros(3), np.ones(3)),
                [(np.zeros(2), np.eye(2, 3))],
                [np.ones((2, 2), bool)],
                0,
            )

    def test_rear_reach_uses_camera_row_and_never_extrapolates(self):
        from scripts.ear_view_limits import rear_reach

        ray = np.zeros(3), np.array([-1.0, 0, 0])
        origin = np.array([166.0, 123.0 + 60])
        matrix = np.array([[-1.0, 0, 0], [0.0, 1.0, 0]])
        result = rear_reach(ray, (origin, matrix), 80)
        self.assertEqual(result["requiredWidthMm"], 87.5)
        self.assertEqual(result["shortfallPx"], 7.5)
        self.assertEqual(rear_reach(ray, (origin, matrix), 90)["shortfallPx"], 0)
        origin[1] = 123 + 54
        self.assertIsNone(rear_reach(ray, (origin, matrix), 80))
        self.assertIsNone(rear_reach(ray, (origin, matrix), None))
