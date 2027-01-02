import unittest

import numpy as np

from scripts.head_pair_review import compare, largest_region


class PairReviewTests(unittest.TestCase):
    def test_identical(self):
        frame = np.eye(7, dtype=np.uint8)
        _, metrics = compare(frame > 0, frame)
        self.assertEqual(metrics["iou"], 1)
        self.assertEqual(metrics["edgeP95Px"], 0)
        self.assertIsNone(metrics["largestMissing"])

    def test_shift(self):
        frame = np.zeros((8, 8), np.uint8)
        frame[2:5, 2:5] = 100
        _, metrics = compare(np.roll(frame, 1, axis=1) > 0, frame)
        self.assertEqual(metrics["largestExcess"]["xyxy"], [2, 2, 3, 5])
        self.assertEqual(metrics["largestMissing"]["pixels"], 3)
        self.assertEqual(metrics["iou"], 0.5)

    def test_diagonal(self):
        self.assertEqual(largest_region(np.eye(5, dtype=bool))["pixels"], 5)

    def test_empty(self):
        with self.assertRaises(ValueError):
            compare(np.ones((5, 5), bool), np.zeros((5, 5)))
