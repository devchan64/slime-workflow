import unittest

import numpy as np

from scripts import review_rear_ear
from workflow.domains.modeling_studio import rear_ear, replay_review


class RearEarTests(unittest.TestCase):
    def test_slope_is_preserved_and_spike_is_reduced(self):
        x, y = np.mgrid[72:89, 805:826]
        plane = np.column_stack(
            (x.ravel(), y.ravel(), (-30 - 0.4 * x - 0.1 * y).ravel())
        )
        np.testing.assert_allclose(rear_ear.fit_depth(plane), 0, atol=1e-7)
        center = len(plane) // 2
        plane[center, 2] += 1
        self.assertLess(rear_ear.fit_depth(plane)[center], -0.8)

    def test_section_uses_rearmost_surface(self):
        panel = np.array(
            [[72, 801, -30], [88, 801, -30], [88, 830, -30], [72, 830, -30]],
            dtype=float,
        )
        points = np.vstack([panel, panel - [0, 0, 5]]) / 1000
        faces = np.array([[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7]])
        np.testing.assert_allclose(review_rear_ear.sample(points, faces), -35)

    def test_invalid_parameters(self):
        for strength in (True, -1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                rear_ear.shape(None, None, strength)
        with self.assertRaisesRegex(ValueError, "평활"):
            replay_review.run(None, dict(stage="freshFace", rearSmoothing=0.5))
