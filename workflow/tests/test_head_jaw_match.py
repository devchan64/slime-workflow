import unittest
from unittest.mock import patch

import numpy as np

from scripts import head_jaw_match as match


class JawMatchTest(unittest.TestCase):
    def test_bilateral_width_only(self):
        points = np.array([[40, 300, 210], [-40, 300, 210], [45, 250, 210]]) / 1000
        camera = np.zeros(3), np.eye(3)[[2, 1, 0]]
        target = np.full(len(range(*match.COLUMNS)), 304)
        result = match.adjust(points, camera, target, 1.5, 4)
        np.testing.assert_array_equal(points[:, 1:], result[:, 1:])
        self.assertAlmostEqual(result[0, 0], 0.0415)
        self.assertEqual(result[0, 0], -result[1, 0])
        np.testing.assert_array_equal(result[2], points[2])

    def test_no_front_improvement_rejected(self):
        target = np.full(len(range(*match.COLUMNS)), 304)
        front = np.ones((1, 1), bool)
        with patch.object(match.ear.review, "camera"), patch.object(
            match.ear, "render", return_value=(None, front)
        ), patch.object(match, "trace", return_value=target), patch.object(
            match, "adjust"
        ), self.assertRaisesRegex(ValueError, "정면"):
            match.choose(None, None, None, target, front)
