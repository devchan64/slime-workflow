import unittest

import numpy as np

from workflow.domains.modeling_studio import lip_weights as lip


class LipWeightTests(unittest.TestCase):
    def setUp(self):
        x, y = np.meshgrid(np.linspace(-0.022, 0.022, 9), np.linspace(0.762, 0.775, 5))
        self.points = np.c_[x.ravel(), y.ravel(), np.full(x.size, 0.085)]
        ids = np.arange(x.size).reshape(x.shape)
        self.rows = ids[1:4]
        a, b, c, d = (
            grid.ravel()
            for grid in (ids[:-1, :-1], ids[:-1, 1:], ids[1:, :-1], ids[1:, 1:])
        )
        self.faces = np.vstack([np.c_[a, b, c], np.c_[b, d, c]])
        self.weights = np.full(x.size, 0.5)
        self.weights[ids[2, [1, -2]]] += 0.1

    def test_symmetry_and_contact_lock(self):
        fitted = lip.fit(self.points, self.faces, self.weights, self.rows, 300)
        np.testing.assert_array_equal(
            fitted[self.rows[-1]], self.weights[self.rows[-1]]
        )
        np.testing.assert_array_equal(
            fitted.reshape(5, 9), fitted.reshape(5, 9)[:, ::-1]
        )
        self.assertLess(fitted[self.rows[1, 1]], 0.6)
        self.assertEqual(self.weights[self.rows[1, 1]], 0.6)

    def test_normal_derivative(self):
        normals, gradient = lip.normal_changes(
            self.points, self.faces, self.weights, 12
        )
        perturbed = self.weights.copy()
        perturbed[self.faces[0, 0]] += 1e-7
        other, _ = lip.normal_changes(self.points, self.faces, perturbed, 12)
        np.testing.assert_allclose(
            (other[0] - normals[0]) / 1e-7, gradient[0, 0], atol=2e-5
        )

    def test_invalid_controls_and_asymmetric_input(self):
        for value in [0, -1, np.nan]:
            with self.assertRaises(ValueError):
                lip.fit(self.points, self.faces, self.weights, self.rows, value)
        self.points[self.rows[0, 0], 0] += 0.001
        with self.assertRaises(ValueError):
            lip.fit(self.points, self.faces, self.weights, self.rows, 300)
