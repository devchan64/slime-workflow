import unittest

import numpy as np

from workflow.domains.modeling_studio import jaw_boundary as jaw


class JawBoundaryTests(unittest.TestCase):
    def test_depth_transition_is_independent_of_reference(self):
        rows = np.arange(65)
        depth = 60 - 12 * np.tanh((rows - 28) / 3)
        self.assertEqual(jaw.transition(depth), 1464)
        self.assertIsNone(jaw.transition(np.ones(65)))
        self.assertIsNone(jaw.transition(depth - 12 * np.tanh((rows - 48) / 3)))
        depth[27] = np.nan
        self.assertIsNone(jaw.transition(depth))
        self.assertFalse(jaw.continuous([1464, None, 1463]))
        self.assertFalse(jaw.continuous([1464, 1450]))

    def test_surface_anchor_follows_visible_triangle(self):
        points = []
        triangles = []
        for row in range(65):
            width = 60 - 12 * np.tanh((row - 28) / 3)
            for z in (-1, 40):
                points.append([-width, 1492 - row, z])
            if row:
                k = row * 2
                triangles.extend([[k - 2, k, k + 1], [k - 2, k + 1, k - 1]])
        mesh = np.array(points) / 1000
        faces = np.array(triangles)
        line, anchors = jaw.extract(mesh, faces, -1)
        self.assertEqual(line, [1464] * 20)
        for z, anchor in zip(jaw.Z_MM, anchors):
            self.assertAlmostEqual(sum(anchor["barycentric"]), 1)
            point = anchor["barycentric"] @ mesh[faces[anchor["triangle"]]]
            np.testing.assert_allclose(point * 1000, [-60, 1464, z], atol=1e-6)
