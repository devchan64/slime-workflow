import unittest

import numpy as np

from scripts.head_projected_patch import displacement


class ProjectedPatchTests(unittest.TestCase):
    def test_fill_and_trim_are_independent(self):
        depth = np.full((32, 32), 10.0)
        mask = np.ones_like(depth, bool)
        depth[15, 13:15] = 6
        depth[15, 16] = 14
        mask[10, 14] = False
        fill = displacement(depth, mask, (0, 0, 31, 31), fill_mm=3, trim_mm=0)
        trim = displacement(depth, mask, (0, 0, 31, 31), fill_mm=0, trim_mm=2)
        self.assertEqual(fill[15, 13], 3)
        self.assertEqual(trim[15, 16], -2)
        self.assertEqual(fill[15, 14], 0)
        self.assertEqual(np.count_nonzero(fill), 1)
        self.assertEqual(np.count_nonzero(trim), 1)

    def test_fair_temple_preserves_symmetry_and_protected_rows(self):
        from unittest.mock import patch

        from scripts import head_projected_patch as brush

        half = np.array(
            [
                [75.0, 165.0, 220.0],
                [73.0, 163.0, 218.0],
                [74.0, 167.0, 218.0],
                [76.0, 165.0, 170.0],
            ]
        )
        reflection = [-1, 1, 1]
        points = np.vstack([half, half * reflection])
        original = points.copy()
        faces = np.array([[0, 1, 2], [0, 3, 1], [1, 3, 2], [2, 3, 0]])
        faces = np.vstack([faces, faces[:, ::-1] + 4])
        mirror = np.roll(np.arange(8), 4)
        with (
            patch.object(brush.head, "world", return_value=points / 1000),
            patch.object(
                brush.review, "camera", return_value=(np.zeros(3), np.eye(3)[::-1])
            ),
        ):
            result = brush.fair_temple(points, faces, mirror, [], steps=1)
        np.testing.assert_array_equal(points, original)
        np.testing.assert_array_equal(result[mirror], result * reflection)
        np.testing.assert_array_equal(result[3], original[3])
        self.assertFalse(np.array_equal(result[0], original[0]))
