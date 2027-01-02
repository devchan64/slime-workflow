import unittest

import numpy as np

from scripts import head_reference_eyes as eyes


class ReferenceEyeTest(unittest.TestCase):
    def test_controls_and_mirror(self):
        points = (
            np.array(
                [
                    [0, 835, 75],
                    [35, 790, 60],
                    [70, 820, 55],
                    [35, 835, 63],
                    [-35, 835, 63],
                    [35, 825, 63],
                ],
                float,
            )
            * 0.001
        )
        result = eyes.widen(points)
        np.testing.assert_array_equal(result[:3], points[:3])
        np.testing.assert_array_equal(result[:, [0, 2]], points[:, [0, 2]])
        self.assertAlmostEqual(result[3, 1], result[4, 1])
        self.assertGreater(result[3, 1], points[3, 1])
        self.assertLess(result[5, 1], points[5, 1])

    def test_vertical_order_across_falloff(self):
        y = np.linspace(0.79, 0.87, 1001)
        points = np.column_stack([np.full_like(y, 0.0345), y, np.full_like(y, 0.065)])
        self.assertTrue((np.diff(eyes.widen(points)[:, 1]) > 0).all())

    def test_canthus_tapers_and_preserves_bilateral_order(self):
        points = (
            np.array(
                [
                    [0, 830, 72],
                    [19, 830, 72],
                    [-19, 830, 72],
                    [22, 770, 70],
                    [24, 828, 30],
                ],
                float,
            )
            * 0.001
        )
        result = eyes.shape_canthus(points)
        np.testing.assert_array_equal(result[[0, 3, 4]], points[[0, 3, 4]])
        np.testing.assert_allclose(result[1] * [-1, 1, 1], result[2])
        self.assertLess(result[1, 0], points[1, 0])
        self.assertLess(result[1, 2], points[1, 2])
        y = np.linspace(0.78, 0.88, 1001)
        column = np.column_stack([np.full_like(y, 0.019), y, np.full_like(y, 0.072)])
        self.assertTrue((np.diff(eyes.shape_canthus(column)[:, 1]) > 0).all())

    def test_contact_symmetric_and_outside_globe(self):
        points = (
            np.array(
                [
                    [19, 830, 76],
                    [-19, 830, 76],
                    [0, 830, 95],
                    [37, 760, 65],
                    [35, 830, 70],
                ],
                float,
            )
            * 0.001
        )
        result = eyes.fit_contact(points, np.empty((0, 3), int))
        np.testing.assert_allclose(result[0] * [-1, 1, 1], result[1])
        np.testing.assert_array_equal(result[2:4], points[2:4])
        self.assertLess(result[0, 2], points[0, 2])
        self.assertGreater(np.linalg.norm(result[4] - [0.0345, 0.8298, 0.051]), 0.019)

    def test_corner_preserves_bridge_and_lowers_only_tip(self):
        points = (
            np.array(
                [
                    [0, 830, 80],
                    [18, 830, 75],
                    [-18, 830, 75],
                    [26, 830, 75],
                    [18, 785, 70],
                ],
                float,
            )
            * 0.001
        )
        result = eyes.refine_corner(points, np.empty((0, 3), int))
        np.testing.assert_array_equal(result[[0, 4]], points[[0, 4]])
        np.testing.assert_allclose(result[1] * [-1, 1, 1], result[2])
        self.assertLess(result[1, 1], points[1, 1])
        self.assertGreater(result[3, 1], points[3, 1])

    def test_wall_preserves_exterior_mirror_and_radial_order(self):
        points = (
            np.array(
                [
                    [0, 830, 90],
                    [34.5, 829.8, 76],
                    [-34.5, 829.8, 76],
                    [34.5, 829.8, 80],
                ],
                float,
            )
            * 0.001
        )
        result = eyes.fit_wall(points, np.array([False, True, True, True]))
        np.testing.assert_array_equal(result[0], points[0])
        np.testing.assert_allclose(result[1] * [-1, 1, 1], result[2])
        self.assertLess(result[1, 2], result[3, 2])
        self.assertLess(result[3, 2], points[3, 2])
        self.assertGreater(result[1, 2], 0.0706)
        with self.assertRaises(ValueError):
            eyes.socket_mask(points, np.array([[0, 1, 2]]))

    def test_upper_lid_keeps_both_seams_and_lower_lid(self):
        grid = eyes.LID_GRID
        points = np.zeros((eyes.LID_END, 3))
        points[grid[0]] = [0.035, 0.837, 0.072]
        points[grid[1]] = [-0.035, 0.837, 0.072]
        points[grid[:, :, 0], 1] = 0.820
        result = eyes.upper_lid(points)
        fixed = grid[:, [0, -1]]
        np.testing.assert_array_equal(result[fixed], points[fixed])
        np.testing.assert_array_equal(result[grid[:, :, 0]], points[grid[:, :, 0]])
        np.testing.assert_allclose(result[grid[0]] * [-1, 1, 1], result[grid[1]])
        self.assertAlmostEqual(result[grid[0, 15, 1], 2] - 0.072, 0.00067)

    def test_arch_error_uses_shared_columns_in_reference_pixels(self):
        actual = np.zeros((12, 3), bool)
        actual[5:, 0:2] = True
        target = np.zeros_like(actual)
        target[1:, 0] = True
        target[9:, 1:] = True
        self.assertEqual(eyes.arch_error(actual, target), 1.0)
        with self.assertRaises(ValueError):
            eyes.arch_error(actual, np.zeros_like(actual))

    def test_arch_preserves_bridge_and_lower_lids(self):
        points = (
            np.array(
                [
                    [0, 839, 75],
                    [34, 820, 72],
                    [31, 839, 72],
                    [-31, 839, 72],
                    [31, 839, 29],
                ],
                float,
            )
            * 0.001
        )
        result = eyes.fit_arch(points)
        np.testing.assert_array_equal(result[[0, 1, 4]], points[[0, 1, 4]])
        np.testing.assert_allclose(result[2] * [-1, 1, 1], result[3])
        self.assertGreater(result[2, 1], points[2, 1])

    def test_lower_lid_limits_motion_near_globe(self):
        points = (
            np.array(
                [
                    [26, 820, 72],
                    [-26, 820, 72],
                    [46, 820, 71],
                    [31, 835, 74],
                    [0, 820, 80],
                    [34.5, 820, 67.5],
                ],
                float,
            )
            * 0.001
        )
        result = eyes.lower_lid(points)
        np.testing.assert_allclose(result[0] * [-1, 1, 1], result[1])
        self.assertGreater(result[0, 1], points[0, 1])
        self.assertLess(result[2, 1], points[2, 1])
        np.testing.assert_array_equal(result[3:], points[3:])

    def test_symmetric_offsets_cancel_asymmetric_smoothing(self):
        source = np.array([[1.0, 1, 0], [-1, 1, 0], [0, 1, 0]])
        proposed = np.array([[2.0, 2, 0], [-1, 1, 0], [1, 1, 0]])
        result = eyes.symmetric_offsets(source, proposed)
        np.testing.assert_allclose(result, [[1.5, 1.5, 0], [-1.5, 1.5, 0], [0, 1, 0]])
        with self.assertRaises(ValueError):
            eyes.symmetric_offsets(source[1:], proposed[1:])
