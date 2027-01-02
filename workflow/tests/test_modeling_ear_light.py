import unittest
from importlib.util import find_spec

import numpy as np

if find_spec("numba"):
    from scripts import head_ear_light as light


@unittest.skipUnless(find_spec("numba"), "선택형 환경광 검수에는 numba가 필요합니다.")
class EarLightTests(unittest.TestCase):
    def test_nearest_matches_direct_search(self):
        triangles = np.random.default_rng(242).normal(size=(70, 3, 3))
        tree = light.hierarchy(triangles)
        origin = np.zeros(3)
        for ray in np.vstack([np.eye(3), light.sphere(48)]):
            hits = [light.intersect(origin, ray, t) for t in triangles]
            expected = min([1.5] + [t for t in hits if t > 0])
            self.assertAlmostEqual(light.nearest(origin, ray, *tree, 1.5), expected)

    def test_reversed_triangle_and_distance_limit(self):
        triangle = np.array([[[-1.0, -1.0, 2.0], [1.0, -1.0, 2.0], [0.0, 1.0, 2.0]]])
        origin = np.zeros(3)
        direction = np.array([0.0, 0.0, 1.0])
        for faces in (triangle, triangle[:, ::-1]):
            tree = light.hierarchy(faces)
            self.assertAlmostEqual(light.nearest(origin, direction, *tree, 5.0), 2.0)
            self.assertAlmostEqual(light.nearest(origin, direction, *tree, 1.0), 1.0)
            self.assertAlmostEqual(light.nearest(origin, -direction, *tree, 5.0), 5.0)
            value = light.visibility(
                origin[None], direction[None], *tree, direction[None], 5.0
            )
            self.assertAlmostEqual(value[0], (2 - light.BIAS_MM) / 5)
