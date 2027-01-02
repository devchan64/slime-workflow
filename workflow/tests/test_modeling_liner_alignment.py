import unittest

import numpy as np

from scripts import head_liner_alignment as alignment


class AlignmentTests(unittest.TestCase):
    def test_shared_shift_separate_from_width(self):
        y, x = np.indices((80, 100))
        mask = (x >= 12) & (x < 80)
        ref = (mask & (y >= 30) & (y < 60), mask & (y >= 22) & (y < 30))
        actual = tuple(np.roll(a, -8, axis=0) for a in ref)
        row = alignment.measure(ref, actual)
        self.assertEqual(row["upperLidPx"], -2)
        self.assertEqual(row["linerTopPx"], -2)
        self.assertEqual(row["linerWidthPx"], 0)
        self.assertEqual(row["diagnostic"]["liner"]["translated"], 1)
        self.assertLess(row["diagnostic"]["liner"]["fixed"], 1)
        with self.assertRaises(ValueError):
            alignment.measure(ref, (actual[0], np.zeros_like(mask)))

    def test_shift_clips_instead_of_wrapping(self):
        mask = np.eye(10, dtype=bool)
        shifted = np.roll(mask, 3, axis=0)
        report = alignment.shift_test((shifted, shifted), (mask, mask), 3)
        self.assertEqual(report["opening"]["translated"], 0.7)

    def test_roll_preserves_original(self):
        mask = np.zeros((300, 300), bool)
        mask[100:200, 20:220] = True
        result = alignment.roll_check(mask, mask.copy(), 194, 80, 2.5)
        self.assertEqual(result["fixed"], 1)
        self.assertLess(result["rotated"], 1)
        self.assertAlmostEqual(result["angleDeg"], 1.25659, places=4)
