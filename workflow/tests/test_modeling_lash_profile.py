import unittest
import numpy as np
from workflow.domains.modeling_studio import replay_lash_profile as lash, replay_review


class LashProfileTest(unittest.TestCase):
    def test_attachment_and_mirror(self):
        grid = np.zeros((56, 12, 3))
        grid[:, :, 0] = np.linspace(0.02, 0.05, 56)[:, None]
        grid[:, :, 2] = 0.07 + np.r_[np.linspace(0, 0.005, 6), np.linspace(0.005, 0, 6)]
        points = grid.reshape(-1, 3).copy()
        mirror = np.array([-1, 1, 1])
        result = lash.profile(points, 1)
        np.testing.assert_array_equal(
            result * mirror, lash.profile(points * mirror, -1)
        )
        shaped = result.reshape(grid.shape)
        np.testing.assert_array_equal(shaped[:, [0, 11]], grid[:, [0, 11]])
        np.testing.assert_allclose(shaped[:, 5, 2], 0.072)
        self.assertAlmostEqual(shaped[-1, 5, 0], 0.049)
        np.testing.assert_array_equal(points, grid.reshape(-1, 3))

    def test_reject_unverified_strip_layout(self):
        self.assertIs(replay_review.RECIPES["lashProfile"][0], lash.from_reviews)
        with self.assertRaises(ValueError):
            lash.build(b"other mesh")
