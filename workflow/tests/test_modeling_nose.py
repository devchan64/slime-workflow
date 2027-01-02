import unittest

import numpy as np

from workflow.domains.modeling_studio import replay_nose


class NoseTest(unittest.TestCase):
    def test_nose_preserves_symmetry_bridge_and_mouth(self):
        points = (
            np.array(
                [
                    [0, 790, 99],
                    [8, 790, 95],
                    [-8, 790, 95],
                    [7, 810, 93],
                    [7, 775, 90],
                    [7, 790, 68],
                ]
            )
            / 1000
        )
        result = replay_nose.shape(points)
        np.testing.assert_array_equal(result[3:], points[3:])
        self.assertEqual(result[0, 0], 0)
        np.testing.assert_array_equal(result[1] * [-1, 1, 1], result[2])
        self.assertLess(result[1, 2], points[1, 2])
        np.testing.assert_array_equal(replay_nose.shape(points, 0), points)
        with self.assertRaises(ValueError):
            replay_nose.shape(points, 1.1)
        with self.assertRaises(ValueError):
            replay_nose.build(b"other", 1)

    def test_nares_attach_each_wall_to_skin_and_inner_cap(self):
        from collections import Counter
        from unittest.mock import patch

        from workflow.domains.modeling_studio import replay_nares

        grid = np.arange(21).reshape(3, 7)
        y, x = np.indices(grid.shape)
        right = (
            np.column_stack([x.ravel() + 4, 790 - y.ravel(), np.full(21, 90)]) / 1000
        )
        points = np.vstack([right, right * [-1, 1, 1]])
        faces = []
        for i in grid[:-1, :-1].ravel():
            faces.extend([[i, i + 7, i + 8], [i, i + 8, i + 1]])
        faces = np.array(faces)
        faces = np.vstack([faces, faces[:, ::-1] + 21])
        with patch.object(replay_nares, "GRID", grid):
            result, triangles, copies, depth, caps = replay_nares.cut(points, faces)
        explicit = replay_nares.cut(points, faces, patch_grid=grid)
        for old, new in zip(
            (result, triangles, copies, depth, caps), explicit, strict=True
        ):
            np.testing.assert_array_equal(old, new)
        for invalid in (grid[:, :6], grid * 0, grid + 42, grid.astype(float)):
            with self.assertRaises(ValueError):
                replay_nares.cut(points, faces, patch_grid=invalid)
        with self.assertRaises(ValueError):
            replay_nares.from_jaw_review(b"other", setback_mm=2, wing_mm=0.6)
        self.assertEqual(len(result), len(points) + len(copies))
        self.assertEqual(len(depth), 160)
        self.assertEqual(len(caps), 10)
        self.assertEqual(len(np.unique(triangles)), len(result))
        directed = Counter(
            (i, j) for tri in triangles for i, j in zip(tri, np.roll(tri, -1))
        )
        for (i, j), count in directed.items():
            if max(i, j) >= len(points):
                self.assertEqual(count, 1)
                self.assertEqual(directed[j, i], 1)
        with self.assertRaises(ValueError):
            replay_nares.build(b"invalid", None)

    def test_opening_adjustment_keeps_center_and_symmetry(self):
        from workflow.domains.modeling_studio import replay_nares as na

        points = (
            np.array(
                [
                    [0, 789, 101],
                    [8, 789, 97],
                    [-8, 789, 97],
                    [7, 805, 85],
                    [7, 776, 87],
                    [6, 790, 42],
                ]
            )
            / 1000
        )
        adjusted = na.move_openings(points, retreat_mm=4.4, arch=1)
        np.testing.assert_array_equal(adjusted[[0, 3, 4, 5]], points[[0, 3, 4, 5]])
        np.testing.assert_array_equal(adjusted[1] * [-1, 1, 1], adjusted[2])
        self.assertAlmostEqual(adjusted[1, 2], 0.0926)
        np.testing.assert_array_equal(
            na.move_openings(points, retreat_mm=0, arch=0), points
        )
        for retreat, arch in ((6, 1), (2, -1), (np.nan, 1)):
            with self.assertRaises(ValueError):
                na.move_openings(points, retreat_mm=retreat, arch=arch)
        with self.assertRaises(ValueError):
            na.refine_openings(b"other", retreat_mm=2, arch=1)
