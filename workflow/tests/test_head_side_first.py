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

    def test_unapproved_view_cannot_create_cache(self):
        with self.assertRaises(ValueError):
            head.prepare(None, 4, None)

    def test_nonuniform_levels_ignore_occluded_extremes(self):
        from scripts import head_surface_overlay as overlay

        ref = np.arange(100, dtype=float) ** 2
        valid = np.arange(100) < 90
        heights = overlay.local_levels(ref, valid)
        ref[~valid] = 1e9
        self.assertEqual(heights, overlay.local_levels(ref, valid))
        self.assertGreater(np.ptp(np.diff(heights)), 0)
        self.assertTrue(np.all(np.diff(heights) >= 0.75))

    def test_ear_to_cheek_mismatch_is_not_fitted(self):
        from scripts import head_surface_overlay as overlay

        side = np.full_like(head.Y, 40.0)
        views = [None] * 3
        views[2] = {
            "yaw": 90,
            "elevation": 0,
            "scale": 4.35,
            "offsetX": -6,
            "offsetY": 0,
        }
        common = np.ones_like(side, dtype=bool)
        offset, matched, ear, expected, _ = overlay.fit_contour_offsets(
            side + 3, side, common, views
        )
        self.assertTrue(expected[210, 330])
        self.assertFalse(ear[210, 330])
        self.assertFalse(matched[210, 330])
        self.assertEqual(offset[210, 330], 0)
        np.testing.assert_allclose(offset, offset[:, ::-1])
