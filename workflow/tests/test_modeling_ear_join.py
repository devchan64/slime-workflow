import unittest
import numpy as np
from workflow.domains.modeling_studio import replay_ear_join as join, replay_review


class EarJoinTest(unittest.TestCase):
    def test_root_rim_lobule_and_concha_are_protected(self):
        grid = np.zeros((103, 134, 3))
        grid[:, :, 0] = 75
        grid[:, :, 1] = 810
        grid[:, :67, 2] = -24
        grid[:, 67:, 2] = 5
        grid[20, :, 0] += 1
        grid[21, 1, 1] = 790
        grid[21, 1, 0] = 80
        original = grid.copy()
        fitted = join.smooth_join(grid)
        np.testing.assert_array_equal(grid, original)
        np.testing.assert_array_equal(fitted[0], grid[0])
        np.testing.assert_array_equal(fitted[48:, :67], grid[48:, :67])
        np.testing.assert_array_equal(fitted[83:], grid[83:])
        np.testing.assert_array_equal(fitted[21, 1], grid[21, 1])
        self.assertLess(fitted[20, 20, 0], 76)
        self.assertLess(fitted[20, 90, 0], 76)

    def test_rejects_unmatched_ear_and_registers_replay(self):
        from unittest.mock import patch

        with (
            patch.object(join.ear, "EAR_START", 0),
            patch.object(join.ear, "EAR_END", 3),
        ):
            with self.assertRaises(ValueError):
                join.paired_rings(
                    np.array([[-0.07, 0.81, 0], [-0.07, 0.81, 0], [0.07, 0.81, 0]])
                )
        self.assertIs(replay_review.RECIPES["earJoin"][0], join.from_reviews)
