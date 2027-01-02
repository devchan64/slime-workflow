import unittest

import numpy as np

from scripts import head_lip_tone as tone


class LipToneTests(unittest.TestCase):
    def test_mirrored_colour_without_crossing_lips(self):
        points = np.zeros((1, 4, 3))
        points[0, :, 0] = [-0.005, 0.005, -0.005, 0.005]
        upper = np.array([True, True, False, False])
        rows = []
        for value in (10, 20, -5):
            colors = np.zeros_like(points)
            colors[0, 0, :] = value
            colors[0, 2, :] = -value
            rows.append((colors, np.ones((1, 4))))
        delta = tone.consensus(points, upper, rows)
        np.testing.assert_allclose(delta[0, :2], 5)
        np.testing.assert_allclose(delta[0, 2:], -5)

    def test_one_view_has_no_vote(self):
        points = np.zeros((1, 2, 3))
        samples = [(np.ones_like(points), np.ones((1, 2)))] + [
            (points, np.zeros((1, 2)))
        ] * 2
        np.testing.assert_array_equal(
            tone.consensus(points, np.ones(2, bool), samples), 0
        )

    def test_reject_unrelated_source(self):
        with self.assertRaises(ValueError):
            tone.build(b"wrong", None, None, 0.65)
