import unittest

import numpy as np
from scripts.ear_fairing import objective, solve


class EarFairingTest(unittest.TestCase):
    def setUp(self):
        self.mesh = np.array(
            [[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [1.0, 1.0, 0.5]]
        )
        self.faces = np.array([[0, 1, 2], [2, 1, 3]])
        self.target = np.array([[0.0, 0.0, -0.3]])

    def test_gradient_including_area_penalties(self):
        loss = objective(self.mesh, self.faces, [3], self.target, 3.0)
        for point in (
            np.zeros(3),
            np.array([-0.4, -0.4, -0.45]),
            np.array([1.0, 1.0, 1.0]),
        ):
            _, gradient = loss(point)
            for axis, delta in enumerate(np.eye(3) * 1e-6):
                slope = (loss(point + delta)[0] - loss(point - delta)[0]) / 2e-6
                self.assertAlmostEqual(gradient[axis], slope, places=5)

    def test_bounded_displacement(self):
        result = solve(self.mesh, self.faces, [3], self.target, [0.1], 1.0)
        self.assertLessEqual(abs(result).max(), 0.1)
        self.assertLess(result[0, 2], 0.0)
        with self.assertRaises(ValueError):
            objective(self.mesh, [[0, 1, 1]], [3], self.target, 1.0)
