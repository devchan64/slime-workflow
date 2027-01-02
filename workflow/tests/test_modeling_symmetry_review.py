import unittest

import numpy as np

from workflow.domains.modeling_studio import head_registration as registration
from workflow.domains.modeling_studio import symmetry_review as symmetry


class SymmetryTest(unittest.TestCase):
    def test_mirrored_surface_measures_triangle_interior_instead_of_vertex(self):
        points = np.array([[2., 0, 0], [-3, -1, -1], [-3, 1, -1], [-3, 0, 1]])
        distances, _ = symmetry.reflection_errors(points, np.array([[1, 2, 3]]))
        self.assertAlmostEqual(distances[0], 1)

    def test_reflected_pairs_and_midline(self):
        for left, right in [('LeftHandIndex2', 'RightHandIndex2'), ('JawAngle_L', 'JawAngle_R'),
                            ('Chin', 'Chin')]:
            self.assertEqual(symmetry.counterpart(left), right)
            self.assertEqual(symmetry.counterpart(right), left)

    def test_separate_front_and_rear_mappings_preserve_depth(self):
        depth = np.array([[1., 2., 3., 4., 5., 6.]])
        front = registration.symmetric(depth, 2.5, 1)
        rear = registration.symmetric(depth[:, ::-1], 2.5, -1)
        np.testing.assert_array_equal(front, [[6, 5, 4, 4, 5, 6]])
        np.testing.assert_array_equal(front, rear)
        missing = registration.symmetric(depth, 3, 1)
        self.assertTrue(np.isnan(missing[0, 0]))
        self.assertEqual(missing[0, 3], 4)

    def test_axis_audit_checks_interior_and_exterior(self):
        tiles = {}
        for key, (axis, direction) in registration.AXES.items():
            rgb = np.full((5, 448, 3), 255, np.uint8)
            rgb[:, 200:247] = 100
            tiles[key] = registration.png(registration.symmetric(rgb, axis, direction))
        self.assertTrue(all(not e['maxPx'] for e in registration.axis_errors(tiles).values()))
        tile = registration.decode(tiles['bodyFront']).copy()
        tile[1, 210] = 20
        tiles['bodyFront'] = registration.png(tile)
        self.assertEqual(registration.axis_errors(tiles)['bodyFront']['mismatchPixels'], 1)
