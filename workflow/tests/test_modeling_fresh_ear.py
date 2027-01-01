import unittest

import numpy as np

from workflow.domains.modeling_studio import fresh_ear, replay_review


class FreshEarTests(unittest.TestCase):
    def test_independent_strengths(self):
        self.assertEqual(fresh_ear.strengths({"conchaStrength": 0}), (0.45, 0, 0.65))
        self.assertIn("freshEarRelief", replay_review.REVIEW_STAGES)
        for value in [True, -1, 1.1, float("nan")]:
            with self.assertRaises(ValueError):
                fresh_ear.strengths({"tragusStrength": value})

    def test_mirrored_displacements_only_in_ear_volume(self):
        points = (
            np.array(
                [
                    [73, 813, -13],
                    [74, 811, -19],
                    [76, 820, -20],
                    [22, 769, 85],
                    [95, 810, -18],
                    [75, 815, -36],
                ],
                dtype=float,
            )
            / 1000
        )
        mirror = np.array([-1, 1, 1])
        np.testing.assert_array_equal(fresh_ear.shape(points, (0, 0, 0)), points)
        for index, amounts in enumerate(np.eye(3).tolist()):
            changed = fresh_ear.shape(points, amounts)
            np.testing.assert_array_equal(changed[:, 1:], points[:, 1:])
            np.testing.assert_array_equal(changed[3:], points[3:])
            np.testing.assert_array_equal(
                fresh_ear.shape(points * mirror, amounts), changed * mirror
            )
            self.assertEqual(
                np.sign(changed[index, 0] - points[index, 0]), (-1 if index == 1 else 1)
            )
