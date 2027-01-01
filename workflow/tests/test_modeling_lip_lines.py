import unittest

import numpy as np

from scripts import review_modeling_lips as lips


class LipLineTests(unittest.TestCase):
    def test_subpixel_occlusion_uses_frontmost_triangle(self):
        vertices = np.array(
            [[0.3, 0.3, 0], [0, 0, 1], [1, 0, 1], [0, 1, 1], [0.3, 0.3, 1]]
        )
        faces = np.array([[1, 2, 3]])
        np.testing.assert_array_equal(
            lips.visible(vertices, faces, [0, 4]), [False, True]
        )

    def test_weak_shadow_or_window_edge_is_not_a_lip_line(self):
        image = np.full((21, 4, 3), 210, dtype=np.uint8)
        image[8, 0] = 50
        image[8, 1] = 205
        image[4, 2] = 50
        self.assertEqual(lips.dark_line(image, 0, 10), 8)
        self.assertIsNone(lips.dark_line(image, 1, 10))
        self.assertIsNone(lips.dark_line(image, 2, 10))
        self.assertIsNone(lips.dark_line(image, 0, 1))

    def test_unrelated_topology_rejected(self):
        with self.assertRaises(ValueError):
            lips.rims(np.eye(3), np.array([[0, 1, 2]]))


class LipOffsetTests(unittest.TestCase):
    def test_constant_vertical_shift_is_reported_separately(self):

        samples = [dict(y=y, darkY=[y - 2]) for y in (7, 8, 9)]
        samples.append(dict(y=3, darkY=[None]))
        summary = lips.line_stats(samples, 0)
        self.assertEqual(summary["medianOffsetPx"], -2)
        self.assertEqual(summary["centeredMeanAbsolutePx"], 0)
        self.assertIsNone(lips.line_stats(samples[:1], 0)["centeredMeanAbsolutePx"])
