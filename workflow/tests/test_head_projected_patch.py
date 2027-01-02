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
