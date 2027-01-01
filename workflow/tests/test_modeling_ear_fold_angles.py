import unittest
from unittest.mock import patch

import numpy as np

from scripts.ear_fold_angles import compare_angles, shared_edges
from workflow.domains.modeling_studio import antihelix_fairing as tool
from workflow.domains.modeling_studio import replay_review


class EarAnglesTest(unittest.TestCase):
    def test_fixed_patch(self):
        before = np.array([[-1, 0, 0], [-1, 1, 0], [-2, 0, 0], [-1, 0, 1]], float)
        after = before.copy()
        after[3] = [0, 0, 0]
        faces = np.array([[0, 1, 2], [1, 0, 3]])
        result = compare_angles(
            before, after, faces, {"ear": ([1000, 0, 0], [1, 1, 1])}
        )["ear"]
        self.assertEqual(result["before"]["maxDeg"], 90)
        self.assertEqual(result["after"]["maxDeg"], 0)
        self.assertEqual(result["before"]["peakEdge"], [0, 1])
        self.assertEqual(len(shared_edges(faces[:0])[0]), 0)
        self.assertEqual(len(shared_edges(np.vstack([faces, [0, 1, 4]]))[0]), 0)

    def test_mirror(self):
        self.assertIs(replay_review.RECIPES[tool.STAGE][0], tool.from_reviews)
        points = np.array([[-1, 0, 0], [1, 0, 0]], float)
        with patch.object(tool, "SHIFTS", ((0, 1, 2, 3),)):
            after = tool.shape(points, 1)
            np.testing.assert_allclose(after[1], [0.999, 0.002, 0.003])
            np.testing.assert_array_equal(after[0] * [-1, 1, 1], after[1])
            with self.assertRaises(ValueError):
                tool.shape(points[:1], 1)
        for strength in [True, float("nan"), -1, 1.2]:
            with self.assertRaises(ValueError):
                tool.shape(points, strength)
