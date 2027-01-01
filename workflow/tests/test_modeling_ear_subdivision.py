import unittest
import numpy as np
from workflow.domains.modeling_studio import ear_subdivision as sub


class EarSubdivisionTest(unittest.TestCase):
    def setUp(self):
        self.points = np.array([[0.0, 0, 0], [1.0, 0, 0], [0.0, 1, 0], [0.0, 0, 1]])
        self.faces = np.array([[0, 2, 1], [0, 1, 3], [0, 3, 2], [1, 2, 3]])

    def test_transition_preserves_closed_oriented_mesh(self):
        for count in (2, 3, 4):
            points, faces, edges = sub.refine(
                self.points, self.faces, (np.arange(4) < count).astype(float)
            )
            np.testing.assert_array_equal(points[:4], self.points)
            self.assertEqual(len(edges), count * (count - 1) // 2)
            self.assertEqual(len(faces), 4 + 2 * len(edges))
            directed = [
                (int(row[i]), int(row[j])) for row in faces for i, j in sub.EDGE_ORDER
            ]
            self.assertEqual(len(set(directed)), len(directed))
            self.assertEqual(set(directed), {(j, i) for i, j in directed})

    def test_rejects_open_border_and_invalid_blending(self):
        with self.assertRaises(ValueError):
            sub.refine(self.points, self.faces[:1], np.ones(4))
        for invalid in (np.zeros(4), np.ones(3), np.full(4, np.nan), np.full(4, 1.1)):
            with self.assertRaises(ValueError):
                sub.refine(self.points, self.faces, invalid)

    def test_morph_and_joint_interpolation(self):
        bones = np.array([[1, 2, 0, 0], [2, 1, 0, 0], [3, 0, 0, 0], [3, 0, 0, 0]])
        skin = np.array(
            [[0.8, 0.2, 0, 0], [0.6, 0.4, 0, 0], [1.0, 0, 0, 0], [1.0, 0, 0, 0]]
        )
        weight = np.ones(4)
        edges = np.array([[0, 1]])
        opposite = np.array([[2, 3]])
        ids, weights = sub.skin_extension(bones, skin, edges, opposite, weight)
        np.testing.assert_array_equal(ids[-1], [1, 2, 3, 0])
        np.testing.assert_allclose(weights[-1], [0.45, 0.30, 0.25, 0])
        offset = self.points**2 * 0.002

        def interpolate(values):
            return sub.interpolate(values, edges, opposite, weight)

        np.testing.assert_allclose(
            interpolate(self.points + offset),
            interpolate(self.points) + interpolate(offset),
        )

    def test_rejects_silent_influence_loss(self):
        with self.assertRaises(ValueError):
            sub.skin_extension(
                np.arange(16).reshape(4, 4),
                np.full((4, 4), 0.25),
                np.array([[0, 1]]),
                np.array([[2, 3]]),
                np.ones(4),
            )
