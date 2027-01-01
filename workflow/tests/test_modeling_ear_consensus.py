import unittest

import numpy as np

from scripts.review_skin_form import ear_occlusion
from workflow.domains.modeling_studio import ear_consensus as fit


class EarConsensusTest(unittest.TestCase):
    def test_symmetric_pair_counts_once(self):
        votes = np.full((2, 8, 4), np.nan)
        votes[:, 1, 0] = 4
        votes[0, 1:3, 1] = [1, 2]
        votes[0, 1:5, 2] = [2, 2, -2, -2]
        votes[1, 1:3, 3] = [-1, -2]
        np.testing.assert_allclose(fit.consensus(votes), [0, 1.5, 0, -1.5])
        self.assertFalse({0, 4}.intersection(fit.FIT_SLOTS))

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            fit.apply_generated(b"wrong", 1, b"", b"")
        with self.assertRaises(ValueError):
            fit.shape(None, None, True, None, None, None)

    def test_opposing_faces_occlude_only_when_facing(self):
        plane = np.array([[70, 800, 0], [73, 800, 0], [70, 803, 0]]) / 1000
        points = np.vstack([plane, plane + [0, 0, 0.003]])
        faces = np.array([[0, 1, 2], [3, 5, 4]])
        normals = np.tile([0.0, 0.0, 1.0], (6, 1))
        np.testing.assert_array_equal(
            ear_occlusion(points, faces, normals), np.zeros(6)
        )
        normals[3:, 2] = -1
        self.assertTrue(np.all(ear_occlusion(points, faces, normals) > 0))
