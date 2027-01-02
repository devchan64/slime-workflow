import unittest

import numpy as np

from scripts.head_eight_review import compare_masks


class HeadEightReviewTest(unittest.TestCase):
    def test_signed_difference_and_baseline(self):
        ref = np.array([[True, True], [False, False]])
        current = np.array([[True, False], [True, True]])
        self.assertEqual(
            compare_masks(ref, current, ref),
            dict(iou=0.25, baselineIoU=1, extraPx=2, missingPx=1),
        )

    def test_invalid_masks(self):
        ref = np.eye(2, dtype=bool)
        for invalid in (ref.astype(int), ref[:1], ref.flatten(), ref & False):
            with self.assertRaises(ValueError):
                compare_masks(invalid, ref, ref)
