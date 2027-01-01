import unittest

import numpy as np

from workflow.domains.modeling_studio import replay_jaw


class JawReplayTest(unittest.TestCase):
    def test_protect_mouth_and_ear_even_if_vertex_order_changes(self):
        points = (
            np.array([[20, 769, 79], [61, 781, 12], [39, 750, 30], [-39, 750, 30]])
            / 1000
        )
        updated = replay_jaw.shape(points, 1)
        np.testing.assert_array_equal(updated[:2], points[:2])
        np.testing.assert_array_equal(updated[2] * [-1, 1, 1], updated[3])
        self.assertLess(updated[2, 1], points[2, 1])
        np.testing.assert_array_equal(updated, replay_jaw.shape(points[::-1], 1)[::-1])
        with self.assertRaises(ValueError):
            replay_jaw.build(b"other", 1)

    def test_neck_overlap_uses_internal_edge_not_bottom(self):
        mask = np.ones((80, 64), bool)
        mask[32:, 32:] = False
        depth = np.zeros_like(mask, float)
        depth[:30] = 60
        cols, line = replay_jaw.trace(depth, mask, [(10, 30), (54, 30)], mask)
        self.assertTrue(np.all(abs(line[cols < 32] - 30) <= 1))
        self.assertTrue(np.all(line[cols >= 32] == 31))

    def test_isolated_neck_shadow_does_not_break_the_jaw_curve(self):
        rows = np.full(25, 40)
        offsets = np.arange(-10, 11)[:, None]
        response = np.zeros((21, 25))
        response[10, :] = 1
        response[19, 12] = 12
        edge = replay_jaw.continuous_edge(
            rows, offsets, response, np.zeros(25, bool), rows
        )
        np.testing.assert_array_equal(edge, rows)
