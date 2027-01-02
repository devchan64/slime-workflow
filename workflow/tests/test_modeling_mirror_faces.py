import unittest

import numpy as np

from scripts.head_mirror_faces import mirror


class MirrorTests(unittest.TestCase):
    def setUp(self):
        self.points = np.array(
            [
                [-1.0, 0, 0],
                [1.0, 0, 0],
                [0, 1.0, 0],
                [0, 0, 1.0],
                [0, -1.0, 0],
                [0, 0, -1.0],
            ]
        )
        self.faces = np.array(
            [
                [0, 1, 2],
                [1, 0, 3],
                [0, 4, 3],
                [0, 5, 4],
                [0, 2, 5],
                [1, 3, 4],
                [1, 4, 5],
                [1, 5, 2],
            ]
        )

    def test_split_and_mirror(self):
        p, f = mirror(self.points, self.faces)
        np.testing.assert_array_equal(p, self.points)
        self.assertFalse(np.any((p[f, 0].min(1) < 0) & (p[f, 0].max(1) > 0)))
        np.testing.assert_array_equal(mirror(p, f)[1], f)

    def test_partial_or_asymmetric(self):
        with self.assertRaises(ValueError):
            mirror(self.points, self.faces[1:])
        self.points[0, 0] = -0.9
        with self.assertRaises(ValueError):
            mirror(self.points, self.faces)
