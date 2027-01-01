import unittest
from unittest.mock import patch

import numpy as np

from scripts import head_rim_sweep as sweep


class RimSweepTests(unittest.TestCase):
    def setUp(self):
        self.points = np.eye(3)
        self.faces = np.array([[0, 1, 2]])
        self.start = self.points, self.faces

    def test_shared_topology_and_original_are_preserved(self):
        target = self.points + [2, 0, 4]
        rows = list(sweep.variants(self.start, (target, self.faces), (0, 0.5, 1)))
        for gain, (points, faces) in rows:
            np.testing.assert_array_equal(points, np.eye(3) + [2 * gain, 0, 4 * gain])
            self.assertIs(faces, self.faces)
        np.testing.assert_array_equal(self.points, np.eye(3))

    def test_incompatible_inputs(self):
        for end in [(self.points, self.faces[:, ::-1]), (self.points + 1, self.faces)]:
            with self.assertRaises(ValueError):
                list(sweep.variants(self.start, end, (0.5,)))
        with self.assertRaises(ValueError):
            list(sweep.variants(self.start, self.start, (np.nan,)))

    def test_rgb_outline_prefers_first_stable_valley_over_dark_inner_line(self):
        row = np.array([160, 155, 120, 158, 170, 80, 180], dtype=np.uint8)
        self.assertEqual(sweep.rgb_outline(row), 2)
        row[2] = 152
        self.assertIsNone(sweep.rgb_outline(row))
        self.assertIsNone(sweep.rgb_outline(np.ones(8)))
        self.assertIsNone(sweep.rgb_outline(np.array([160, np.nan, 170])))

    def test_rear_requirement_uses_clipped_crossing_and_pixel_scale(self):
        side = np.array([100.0, 0, 0]), np.diag([2.0, 1.0, 1.0])
        rear = (
            np.zeros(3),
            np.array([[0.0, 0.0, 1.0], [0.0, 1.0, 0.0], [-1.0, 0.0, 0.0]]),
        )
        section = np.array([[10.0, 20.0, 70.0]]), np.array([[10.0, 40.0, 90.0]])
        # 깊이 80에서 열 30으로 잘린다. 목표 21에 1 px를 허용하면 8 px = 4 mm다.
        self.assertAlmostEqual(
            sweep.rear_requirement(side, rear, 21, 10, section, 80, 1), 4
        )
        self.assertEqual(sweep.rear_requirement(side, rear, 32, 10, section, 80, 1), 0)
        with self.assertRaises(ValueError):
            sweep.rear_requirement(side, rear, 21, 10, section, 95, 1)
        with self.assertRaises(ValueError):
            sweep.rear_requirement(side, side, 21, 10, section, 80, 1)

    def test_cached_mask_detects_regression_before_contours(self):
        mask = np.ones((5, 5), bool)
        changed = mask.copy()
        changed[0, 0] = False
        with (
            patch.object(sweep.ear, "render", return_value=(mask, changed)),
            self.assertRaisesRegex(ValueError, "1 px"),
        ):
            sweep.measure(self.start, None, {0: (mask, mask, mask, mask, None)})
