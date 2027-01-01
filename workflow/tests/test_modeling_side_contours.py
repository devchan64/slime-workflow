import unittest

import numpy as np

from scripts import head_side_contours as side


class SideContoursTests(unittest.TestCase):
    def test_candidate_uses_registered_scale(self):
        field = np.arange(100, dtype=float).reshape(10, 10)
        mask = np.ones_like(field, bool)
        ref, base, changed = side.normalize((field * 2 + 3, field, field + 10), mask)
        np.testing.assert_allclose(ref, base)
        self.assertTrue(np.all(changed > base))

    def test_empty_or_constant_depth_rejected(self):
        field = np.zeros((10, 10))
        for valid in (True, False):
            with self.assertRaises(ValueError):
                side.normalize([field] * 3, np.full(field.shape, valid))

    def test_missing_contour_is_counted(self):
        field = np.zeros((300, 300))
        field[:, 160:] = 1.0
        scores = side.distances(
            [field, field, np.zeros_like(field)], np.ones_like(field, bool)
        )
        base, missing = scores["innerEar"]
        self.assertEqual(base["meanPx"], 0.0)
        self.assertEqual(missing["meanPx"], side.LIMIT)
        self.assertEqual(missing["capped"], missing["count"])
        self.assertIsNone(scores["cheek"][0]["meanPx"])
