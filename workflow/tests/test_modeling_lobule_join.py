import unittest
import numpy as np
from workflow.domains.modeling_studio import lobule_join as join


class LobuleJoinTests(unittest.TestCase):
    def setUp(self):
        side = (
            np.array([[66, 782, -10], [65, 783, -9], [67, 783, -9]], dtype=float) / 1000
        )
        self.points = np.vstack([side, side * [-1, 1, 1]])
        self.faces = np.array([[0, 1, 2], [3, 5, 4]])

    def test_only_connected_neighbors(self):
        weights = join.neighbor_average(self.faces, 6, [0]).toarray()
        np.testing.assert_allclose(weights, [[0, 0.5, 0.5, 0, 0, 0]])
        with self.assertRaises(ValueError):
            join.neighbor_average(self.faces, 7, [6])

    def test_mirror_and_linear_strength(self):
        base = self.points.copy()
        full = join.shape(base, self.faces, 1)
        half = join.shape(base, self.faces, 0.5)
        np.testing.assert_allclose(full[:3] * [-1, 1, 1], full[3:])
        np.testing.assert_allclose(half, (base + full) / 2)
        np.testing.assert_array_equal(base, self.points)
        self.assertFalse(np.array_equal(base, full))

    def test_invalid_inputs(self):
        for value in [True, -0.5, 2, np.nan]:
            with self.assertRaises(ValueError):
                join.shape(self.points, self.faces, value)
        with self.assertRaisesRegex(ValueError, "대칭"):
            join.shape(self.points[:3], self.faces[:1], 1)
        with self.assertRaisesRegex(ValueError, "기준본"):
            join.apply_generated(b"wrong", 1)
