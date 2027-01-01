import unittest
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import auricle_section as fold
from workflow.domains.modeling_studio import replay_review


class AuricleFoldTest(unittest.TestCase):
    def test_bowl_ridge_and_root(self):
        # 귀 좌표 u,v에서 단면을 구성한다.
        u = np.array([60, 68, 60, 60])
        v = np.array([46, 51, 26, 46])
        points = (
            np.column_stack(
                [0.6 * u + 0.8 * v, [811, 811, 811, 740], -0.8 * u + 0.6 * v]
            )
            / 1000
        )
        points = np.vstack([points, points * [-1, 1, 1]])
        delta = fold.relief(points) * 1000
        self.assertLess(delta[0], -2)
        self.assertGreater(delta[1], 2)
        np.testing.assert_array_equal(delta[:4], delta[4:])
        np.testing.assert_array_equal(delta[2:4], 0)
        with patch.object(fold.replay_lashes, "SOCKET_START", 4):
            np.testing.assert_array_equal(fold.relief(points)[4:], 0)

    def test_guard(self):
        self.assertIn(fold.STAGE, replay_review.REVIEW_STAGES)
        with self.assertRaises(ValueError):
            fold.apply_generated(b"wrong", 1, b"wrong")
        for value in (True, -1, 1.1, float("nan")):
            with self.assertRaises(ValueError):
                fold.shape(None, None, None, value)

    def test_distinct_recipes(self):
        from workflow.domains.modeling_studio import auricle_fold as legacy

        self.assertEqual(
            (legacy.STAGE, legacy.STRENGTH), ("auricleFold", "foldStrength")
        )
        self.assertEqual(
            (fold.STAGE, fold.STRENGTH), ("auricleSection", "auricleSectionStrength")
        )
        self.assertNotEqual(legacy.SOURCE, fold.SOURCE)
