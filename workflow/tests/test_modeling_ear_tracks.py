import unittest

import numpy as np

from scripts.ear_surface_tracks import occluded, track


class EarTrackTests(unittest.TestCase):
    def test_fractional_visibility(self):
        surface = np.array([[0.0, 0, 1], [1, 0, 1], [0, 1, 1]])
        samples = np.array([[0.2, 0.3, 0], [0.2, 0.3, 1], [0.6, 0.6, 0], [0.2, 0.3, 2]])
        for winding in ([0, 1, 2], [2, 1, 0]):
            hidden = occluded(samples, surface, np.array([winding, [0, 0, 0]]))
            np.testing.assert_array_equal(hidden, [True, False, False, False])

    def test_moving_point_outside_fixed_patch(self):
        ids = np.array([[[0, 1, 2], [0, 1, 2]]])
        weights = np.array([[[0.5, 0.5, 0], [0, 0, 1]]])
        ref = np.array([[0.0, 2.0]])
        valid = np.ones_like(ref, dtype=bool)
        frame = (ref, valid, np.zeros((1, 2, 3)), ids, weights)
        points = np.array([[0.002, 0, 0]] * 3)
        projection = np.array([[0.0, 0, 1], [1, 0, 1], [2, 0, 1]])
        args = (
            frame,
            points,
            projection,
            np.array([[0, 1, 2]]),
            ref,
            valid,
            {"ear": (np.zeros(3), np.ones(3))},
        )
        row = track(*args, 1)["ear"]
        self.assertEqual(
            row,
            {
                "source": 2,
                "unsupported": 1,
                "occluded": 0,
                "count": 1,
                "outsideAmongTracked": 1,
                "before": 0,
                "after": 0,
            },
        )
        self.assertIsNone(track(*args, 2)["ear"]["after"])
        previous = np.array([[0.0, 0, 3], [1, 0, 3], [1, 0, 0]])
        pair = track(*args, 1, previous=previous)["ear"]["paired"]
        self.assertEqual(
            pair, {"previousCount": 2, "count": 1, "before": 2.0, "after": 0.0}
        )
        self.assertIsNone(track(*args, 2, previous=previous)["ear"]["paired"]["after"])
