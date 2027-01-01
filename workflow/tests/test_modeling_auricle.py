import unittest

import numpy as np
from workflow.domains.modeling_studio import replay_auricle


class AuricleTest(unittest.TestCase):
    def test_width_changes_have_opposite_signs_at_rim_and_lobe(self):
        p = (
            np.array([[91, 818, -23], [84, 787, -12], [68, 810, -10], [0, 840, 90]])
            / 1000
        )
        mirror = [-1, 1, 1]
        updated = replay_auricle.shape(p, 1)
        self.assertGreater(updated[0, 0], p[0, 0])
        self.assertLess(updated[1, 0], p[1, 0])
        np.testing.assert_array_equal(updated[2:], p[2:])
        np.testing.assert_array_equal(
            replay_auricle.shape(p * mirror, 1), updated * mirror
        )
        np.testing.assert_array_equal(replay_auricle.shape(p, 0), p)
        with self.assertRaises(ValueError):
            replay_auricle.build(b"invalid", 1)

    def test_concha_preserves_outer_rings_and_rejects_missing_pair(self):
        from unittest.mock import patch
        from workflow.domains.modeling_studio import replay_concha as concha

        right = np.column_stack(
            [np.linspace(0.076, 0.084, 84), np.full(84, 0.811), np.full(84, -0.014)]
        )
        points = np.vstack([right, right * [-1, 1, 1]])
        with patch.multiple(concha, EAR_START=84, EAR_END=168, RING_SIZE=1):
            result = concha.shape(points, 1)
            np.testing.assert_array_equal(result[:61], right[:61])
            np.testing.assert_array_equal(result[84:], result[:84] * [-1, 1, 1])
            self.assertFalse(np.array_equal(result[61:84], right[61:]))
            points[-1, 0] -= 0.01
            with self.assertRaises(ValueError):
                concha.shape(points, 1)
