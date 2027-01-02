import unittest

import numpy as np

from scripts.head_helix_shear import fair_rim, shear


class HelixTests(unittest.TestCase):
    def test_root_width_and_depth(self):
        p = np.array(
            [
                [0.077, 0.81, -0.025],
                [0.094, 0.81, -0.041],
                [-0.094, 0.81, -0.041],
                [0.094, 0.81, -0.045],
            ]
        )
        q = shear(p, 6)
        np.testing.assert_array_equal(q[:, :2], p[:, :2])
        np.testing.assert_allclose(q[:, 2], [-0.025, -0.035, -0.035, -0.039])

    def test_limits(self):
        for value in (np.nan, 19, -20):
            with self.assertRaises(ValueError):
                shear(np.zeros((1, 3)), value)

    def test_fair_rim_keeps_root_and_mirror(self):
        side = np.array(
            [
                [0.09, 0.815, -0.04],
                [0.09, 0.815, -0.035],
                [0.074, 0.811, -0.037],
                [0.074, 0.819, -0.037],
            ]
        )
        p = np.vstack([side, side * [-1, 1, 1]])
        f = np.array([[0, 1, 2], [1, 0, 3], [0, 2, 3], [1, 3, 2]])
        faces = np.vstack([f, 4 + f[:, ::-1]])
        q = fair_rim(p, faces, passes=0)
        np.testing.assert_array_equal(q[2:4], p[2:4])
        np.testing.assert_allclose(q[:4], q[4:] * [-1, 1, 1])
        self.assertLess(q[0, 2], p[0, 2])
        with self.assertRaises(ValueError):
            fair_rim(p[:4], f)

    def test_fairing_cannot_leak_into_expression(self):
        from scripts.head_helix_shear import expression_delta

        points = np.array([[0.091, 0.81, -0.04], [0.02, 0.77, 0.09]])
        delta = np.array([[0.0, 0.0, 0.0], [0.0, 0.001, 0.0]])
        np.testing.assert_allclose(expression_delta(points, delta, 6), delta)

    def test_checkpoints(self):
        from scripts.head_helix_shear import rim_candidates

        for values in ([], [2, 1], [3, 3], [-1], [65]):
            with self.assertRaises(ValueError):
                list(rim_candidates(None, None, values))

    def test_batch_matches_individual(self):
        from scripts.head_helix_shear import rim_candidates

        side = np.array(
            [
                [0.09, 0.815, -0.04],
                [0.09, 0.815, -0.035],
                [0.074, 0.811, -0.037],
                [0.074, 0.819, -0.037],
            ]
        )
        p = np.vstack([side, side * [-1, 1, 1]])
        f = np.array([[0, 1, 2], [1, 0, 3], [0, 2, 3], [1, 3, 2]])
        faces = np.vstack([f, 4 + f[:, ::-1]])
        results = dict(rim_candidates(p, faces, [0, 1, 3]))
        self.assertEqual(list(results), [0, 1, 3])
        for n, q in results.items():
            np.testing.assert_array_equal(q, fair_rim(p, faces, passes=n))

    def test_detects_unintended_ear_motion(self):
        from scripts.head_helix_shear import check_static_ears

        points = np.array([[0.09, 0.81, -0.04]])
        with self.assertRaises(ValueError):
            check_static_ears(points, np.array([[0.0, 0.0, 0.001]]))
