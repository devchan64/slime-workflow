import unittest

import numpy as np

from workflow.domains.modeling_studio import facial_expression as expressions, geometry, modeling


class FacialExpressionTests(unittest.TestCase):
    def setUp(self):
        self.points = np.array([[-1., 0, 0], [1., 0, 0], [0, 0.3, 0], [0, 2., 0]])

    def test_lip_shapes_preserve_reflection_and_protected_region(self):
        offsets = expressions.offsets(self.points, [0, 0, 0], 1)
        for delta in offsets.values():
            np.testing.assert_allclose(delta[0] * [-1, 1, 1], delta[1])
            np.testing.assert_equal(delta[3], 0)
        self.assertGreater(offsets["LipSmile"][1, 1], 0)
        self.assertLess(offsets["LipRound"][1, 0], 0)
        self.assertGreater(offsets["LipSpread"][1, 0], 0)

    def test_add_shapes_preserves_positions_and_rejects_repeat(self):
        model = geometry.StudioBinaryModel()
        modeling.append_mesh_geometry(
            model, "Head", self.points, np.array([[0, 1, 2], [0, 2, 3]]), [1, 1, 1, 1]
        )
        original = model.serialize_binary_model()
        result = expressions.generate(original, [0, 0, 0], 1)
        saved = geometry.parse_binary_model(result)
        self.assertEqual(saved.meshes[0]["weights"], [0, 0, 0])
        self.assertEqual(saved.meshes[0]["extras"]["targetNames"], ["LipSmile", "LipRound", "LipSpread"])
        np.testing.assert_allclose(next(saved.collect_mesh_parts())[2], self.points)
        with self.assertRaises(ValueError):
            expressions.generate(result, [0, 0, 0], 1)
        with self.assertRaises(ValueError):
            expressions.generate(original, [0, 0, 0], 0)
