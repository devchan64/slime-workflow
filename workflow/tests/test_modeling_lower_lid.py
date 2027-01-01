import unittest

import numpy as np

from workflow.domains.modeling_studio import (
    replay_lower_lid as lower,
    replay_lashes as lash,
    replay_review,
)


class LowerLidTest(unittest.TestCase):
    def test_only_lower_skin_changes_and_seams_stay_fixed(self):
        count = lash.LID_ROWS * lash.RING_SIZE
        end = lash.LID_START + 2 * count
        colors = np.full((end + 10, 3), 0.55, np.float32)
        result = lower.adjust(colors)
        np.testing.assert_array_equal(colors, 0.55 * np.ones_like(colors))
        np.testing.assert_array_equal(
            result[: lash.LID_START], colors[: lash.LID_START]
        )
        np.testing.assert_array_equal(result[end:], colors[end:])
        delta = (result - colors)[lash.LID_START : end].reshape(
            2, lash.LID_ROWS, lash.RING_SIZE, 3
        )
        np.testing.assert_array_equal(delta[0], delta[1])
        self.assertFalse(delta[:, [0, -1]].any())
        self.assertFalse(delta[:, :, :29].any())
        self.assertFalse(delta[:, :, 95:].any())
        self.assertLess(delta[0, 4, 50, 1], 0)
        self.assertGreater(delta[0, 14, 80, 1], 0)

    def test_replay_checks_source_before_reading_vertex_ranges(self):
        self.assertIs(replay_review.RECIPES["lowerLid"][0], lower.from_reviews)
        with self.assertRaises(ValueError):
            lower.build(b"wrong revision")
