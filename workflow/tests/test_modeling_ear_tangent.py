import unittest

import numpy as np

from scripts.ear_tangent_review import left_turns


class TangentTest(unittest.TestCase):
    def test_shared_edge_must_be_extremum_in_current_view(self):
        triangles = np.array(
            [[[0, -1, 0], [0, 1, 0], [2, 1, -2]], [[0, 1, 0], [0, -1, 0], [2, 1, 2]]],
            float,
        )
        result = left_turns(triangles, 0, np.array([1, 0, 0]))
        np.testing.assert_allclose(result, [[0, 0, 0]])
        self.assertEqual(len(left_turns(triangles, 0, np.array([0, 0, 1]))), 0)
        self.assertEqual(len(left_turns(triangles, 0, np.array([-1, 0, 0]))), 0)
        self.assertEqual(len(left_turns(triangles, 2, np.array([1, 0, 0]))), 0)
