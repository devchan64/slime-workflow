import unittest

import numpy as np

from scripts.ear_contour_pair import compare


class EarContourPairTest(unittest.TestCase):
    def test_visible_section_uses_one_scale_and_excludes_occlusion(self):
        reference = np.indices((400, 400))[1].astype(float)
        before = 2 * reference + 5
        after = before.copy()
        after[208, 180:190] += 7
        mask = np.ones_like(before, bool)
        visible = mask.copy()
        visible[208, 120] = False
        _, result = compare(reference, mask, (before, mask), (after, visible), 2)
        self.assertEqual(result["rowPixels"], 131)
        self.assertAlmostEqual(result["rowMaeMm"][0], 0)
        self.assertAlmostEqual(result["rowMaeMm"][1], 70 / 131)

    def test_no_common_surface(self):
        depth = np.ones((400, 400))
        mask = np.zeros_like(depth, bool)
        with self.assertRaises(ValueError):
            compare(depth, mask, (depth, mask), (depth, mask), 3)
