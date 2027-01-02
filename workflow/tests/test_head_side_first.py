import unittest

import numpy as np

from scripts import head_side_first as head


class SideFirstTest(unittest.TestCase):
    def test_only_one_open_neck(self):
        points = np.array([[0, 0, 0], [1, 0, 0], [0, 0, 1], [0, 1, 0]])
        faces = np.array([[0, 1, 3], [1, 2, 3], [2, 0, 3]])
        self.assertEqual(head.check_boundary(points, faces), 3)
        with self.assertRaises(ValueError):
            head.check_boundary(points, np.vstack([faces, [0, 1, 2]]))
        with self.assertRaises(ValueError):
            head.check_boundary(
                np.vstack([points, points + [3, 0, 0]]), np.vstack([faces, faces + 4])
            )

    def test_ear_levels_move_inside_unchanged_mask(self):
        depth = np.exp(-((head.X - 160) ** 2 + (head.Y - 210) ** 2) / 1600)
        mask = np.ones_like(depth, dtype=bool)

        def distance(candidate):
            return head.ear_error(depth, mask, candidate, mask, (1, 100))

        self.assertEqual(distance(depth), 0)
        self.assertGreater(distance(np.roll(depth, 8, axis=1)), 1)
