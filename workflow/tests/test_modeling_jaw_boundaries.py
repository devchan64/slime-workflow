import unittest

import numpy as np

from scripts.review_jaw_depth import boundary_changes


class JawBoundariesTest(unittest.TestCase):
    def test_opposing_errors(self):
        masks = (
            np.arange(344)[None, :, None]
            <= np.array([[339, 339], [342, 342], [340, 341]])[:, None, :]
        )
        result = boundary_changes([0, 1], [[332, 329], [337, 334], [338, 335]], masks)
        self.assertEqual(result["oppositeX"], [0, 1])
        self.assertEqual(result["changes"][0]["traceErrorPx"], [5, 6])
        self.assertEqual(result["changes"][0]["bottomErrorPx"], [3, 1])

    def test_missing_foreground(self):
        masks = np.ones((3, 5, 2), dtype=bool)
        masks[2, :, 0] = False
        lines = np.ones((3, 2), dtype=int)
        report = boundary_changes([0, 1], lines, masks)
        self.assertEqual(report["missingX"], [0])
        self.assertEqual(report["changes"], [])
        masks[0, :, 1] = False
        with self.assertRaises(ValueError):
            boundary_changes([0, 1], lines, masks)
