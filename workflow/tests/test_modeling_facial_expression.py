import unittest

import numpy as np

from workflow.domains.modeling_studio import facial_expression as expressions
from workflow.domains.modeling_studio import (
    geometry,
    modeling,
)


class FacialExpressionTests(unittest.TestCase):
    def setUp(self):
        self.points = np.array([[-1.0, 0, 0], [1.0, 0, 0], [0, 0.3, 0], [0, 2.0, 0]])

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
        self.assertEqual(
            saved.meshes[0]["extras"]["targetNames"],
            ["LipSmile", "LipRound", "LipSpread"],
        )
        np.testing.assert_allclose(next(saved.collect_mesh_parts())[2], self.points)
        with self.assertRaises(ValueError):
            expressions.generate(result, [0, 0, 0], 1)
        with self.assertRaises(ValueError):
            expressions.generate(original, [0, 0, 0], 0)

    def test_existing_blink_channels_keep_keys_and_shared_sampler(self):
        for interpolation, rows in (("LINEAR", 2), ("CUBICSPLINE", 6)):
            model = geometry.StudioBinaryModel()
            times = model.append_accessor_values([0, 1], "SCALAR")
            values = np.arange(rows * 2).reshape(rows, 2)
            output = model.append_accessor_values(values, "SCALAR")
            clip = {
                "channels": [
                    {"sampler": 0, "target": {"node": node, "path": "weights"}}
                    for node in (0, 1)
                ],
                "samplers": [
                    {"input": times, "output": output, "interpolation": interpolation}
                ],
            }
            model.document["animations"] = [clip]
            expressions.extend_keys(model, 0, 2, 3)
            for channel in clip["channels"]:
                sampler = clip["samplers"][channel["sampler"]]
                result = model.read_accessor_values(sampler["output"]).reshape(rows, -1)
                np.testing.assert_array_equal(result[:, :2], values)
                if channel["target"]["node"] == 0:
                    np.testing.assert_array_equal(result[:, 2:], np.zeros((rows, 3)))
                else:
                    self.assertEqual(result.shape, values.shape)
            with self.assertRaises(ValueError):
                expressions.extend_keys(model, 0, 2, 3)
