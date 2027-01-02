import unittest
from importlib.util import find_spec

import numpy as np

if find_spec("numba"):
    from scripts import head_lip_light as lip


@unittest.skipUnless(find_spec("numba"), "광선 검수에는 numba가 필요합니다.")
class LipLightTests(unittest.TestCase):
    def test_blocked_light_changes_shading_without_changing_normals(self):
        point = np.zeros((1, 3))
        normal = np.array([[0.0, 0.0, 1.0]])
        wall = np.array([[[-20.0, -20.0, 1.0], [20.0, -20.0, 1.0], [0.0, 20.0, 1.0]]])
        lit = lip.illumination(point, normal, -wall, np.eye(3))
        blocked = lip.illumination(point, normal, wall, np.eye(3))
        np.testing.assert_array_equal(lit[0], blocked[0])
        self.assertEqual(lit[3][0], 1)
        self.assertLess(blocked[3][0], 0.5)
        self.assertLess(blocked[1][0], lit[1][0])
        self.assertLess(blocked[2][0], lit[2][0])
