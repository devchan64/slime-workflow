import unittest
from unittest.mock import patch

import numpy as np

from scripts import benchmark_fresh_ear as benchmark


class FixedEarReviewTests(unittest.TestCase):
    def test_opposing_controls_do_not_freeze_affected_faces(self):
        base = np.zeros((6, 3))
        faces = np.arange(6).reshape(2, 3)

        def opposing(points, amounts):
            result = points.copy()
            result[1, 0] = amounts[0] - amounts[1]
            return result

        with patch.object(benchmark.fresh_ear, "shape", opposing):
            fixed, ids, patch_faces = benchmark.split_faces(base, faces)
        np.testing.assert_array_equal(fixed, faces[1:])
        np.testing.assert_array_equal(ids[patch_faces], faces[:1])

    def test_same_pixels_required_even_when_a_candidate_is_missing_depth(self):
        region = [(0, np.array([[True, True, False]]), np.array([1.0, 2.0]))]
        self.assertEqual(
            benchmark.evaluate([np.array([[3.0, 4.0, -np.inf]])], region), [0.0]
        )
        with self.assertRaises(ValueError):
            benchmark.evaluate([np.array([[3.0, -np.inf, 5.0]])], region)
