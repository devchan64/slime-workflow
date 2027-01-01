import unittest

import numpy as np

from scripts.review_ear_landmarks import MATCH_ORDER, front_outline
from workflow.domains.modeling_studio import helix_arc, replay_review


class HelixArcTest(unittest.TestCase):
    def test_front_first(self):
        self.assertEqual(MATCH_ORDER, (0, 2, 1, 3))
        a = np.zeros((414, 414), bool)
        a[:, 60:300] = True
        self.assertEqual(front_outline(np.roll(a, 2, axis=1), a)["meanAbsPx"], 2)
        a[170] = False
        with self.assertRaises(ValueError):
            front_outline(a, a)

    def test_symmetric(self):
        self.assertIs(replay_review.RECIPES[helix_arc.STAGE][0], helix_arc.from_reviews)
        p = np.array([[-86, 836, -18], [-88, 835, -20], [-87, 837, -19]], float) * 0.001
        p = np.vstack([p, p * [-1, 1, 1]])
        f = np.array([[0, 1, 2], [3, 5, 4]])
        m = helix_arc.shape(p, f, 1)
        np.testing.assert_allclose(m[:3] * [-1, 1, 1], m[3:])
        np.testing.assert_allclose(helix_arc.shape(p, f, 0.5), (m + p) / 2)
        with self.assertRaises(ValueError):
            helix_arc.shape(p, f, 1.1)
