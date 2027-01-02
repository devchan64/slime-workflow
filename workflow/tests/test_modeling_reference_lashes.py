import unittest

import numpy as np

from scripts import head_reference_lashes as lashes


class LashPathTest(unittest.TestCase):
    def test_unordered_symmetric_loop(self):
        ring = np.array([3, 2, 1, 0])
        faces = np.array([[0, 1, 4], [1, 2, 4], [2, 3, 4], [3, 0, 4]])
        points = np.array([[2, 0, 0], [3, 1, 0], [4, 0, 0], [3, -1, 0], [3, 0, 0]])
        for side in (1, -1):
            np.testing.assert_array_equal(
                lashes.upper_path(ring, points * [side, 1, 1], faces), [0, 1, 2]
            )
        with self.assertRaises(ValueError):
            lashes.upper_path(ring, points, faces[:-1])

    def test_dark_iris_is_not_part_of_upper_line(self):
        rgb = np.zeros((60, 96, 3), np.uint8)
        mask = lashes.reference_line(rgb, 0)
        self.assertTrue(mask.any())
        self.assertFalse((mask & lashes.eyes.eye.reference(0)).any())
        self.assertFalse(lashes.reference_line(rgb + 255, 0).any())

    def test_wing_preserves_root_center_and_closed_shape(self):
        rim = np.column_stack((np.arange(30), np.zeros((30, 2))))
        for closed in (0, 1):
            old, _ = lashes.contour_strip(rim, closed, 1, lashes.STYLE)
            new, _ = lashes.wing_strip(rim, closed, 1, lashes.STYLE)
            if closed:
                np.testing.assert_array_equal(old, new)
            np.testing.assert_allclose(
                old[::12] + old[11::12], new[::12] + new[11::12], atol=1e-10
            )
