import unittest
import numpy as np
from workflow.domains.modeling_studio import display_glb, geometry, modeling


class DisplayModelTests(unittest.TestCase):
    def setUp(self):
        self.model = geometry.StudioBinaryModel()
        self.model.append_accessor_values(np.ones((200, 3)), geometry.GLB_VECTOR_FORMAT)
        modeling.append_mesh_geometry(
            self.model, "Head", np.eye(3), np.array([[0, 1, 2]]), [1, 1, 1, 1]
        )

    def test_compact_preserves_used_data(self):
        source = self.model.serialize_binary_model()
        output = display_glb.compact(source)
        self.assertLess(len(output), len(source))
        self.assertEqual(source, self.model.serialize_binary_model())
        self.assertEqual(output, display_glb.compact(output))
        before = list(self.model.collect_mesh_parts())[0]
        after = list(geometry.parse_binary_model(output).collect_mesh_parts())[0]
        for old, new in zip(before[2:], after[2:], strict=True):
            np.testing.assert_array_equal(old, new)

    def test_other_references_keep_original(self):
        for key in ("skins", "animations", "images", "extensionsUsed"):
            self.model.document[key] = []
            source = self.model.serialize_binary_model()
            self.assertIs(source, display_glb.compact(source))
            del self.model.document[key]

    def test_skin_and_blink_buffers_survive_compaction(self):
        matrices = np.eye(4)[None]
        delta = np.eye(3) * 0.01
        bind = self.model.append_accessor_values(matrices, geometry.GLB_MATRIX_FORMAT)
        blink = self.model.append_accessor_values(delta, geometry.GLB_VECTOR_FORMAT)
        self.model.document["skins"] = [dict(joints=[0], inverseBindMatrices=bind)]
        self.model.meshes[0]["primitives"][0]["targets"] = [dict(POSITION=blink)]
        source = self.model.serialize_binary_model()
        output = display_glb.compact(source)
        self.assertLess(len(output), len(source))
        saved = geometry.parse_binary_model(output)
        target = saved.meshes[0]["primitives"][0]["targets"][0]["POSITION"]
        inverse = saved.document["skins"][0]["inverseBindMatrices"]
        np.testing.assert_allclose(saved.read_accessor_values(target), delta)
        np.testing.assert_allclose(
            saved.read_accessor_values(inverse).reshape(1, 4, 4), matrices
        )

    def test_multiple_clips_share_time_accessor(self):
        times = self.model.append_accessor_values(
            np.arange(3.0), geometry.GLB_SCALAR_FORMAT
        )
        values = self.model.append_accessor_values(
            np.eye(3), geometry.GLB_VECTOR_FORMAT
        )
        self.model.document["animations"] = [
            {
                "samplers": [{"input": times, "output": values}],
                "channels": [
                    {"sampler": 0, "target": {"node": 0, "path": "translation"}}
                ],
            }
            for _ in range(2)
        ]
        source = self.model.serialize_binary_model()
        output = display_glb.compact(source)
        self.assertLess(len(output), len(source))
        self.assertEqual(display_glb.compact(output), output)
        saved = geometry.parse_binary_model(output)
        for clip in saved.document["animations"]:
            sampler = clip["samplers"][0]
            self.assertEqual(clip["channels"][0]["sampler"], 0)
            np.testing.assert_array_equal(
                saved.read_accessor_values(sampler["input"]).ravel(), np.arange(3.0)
            )
            np.testing.assert_array_equal(
                saved.read_accessor_values(sampler["output"]), np.eye(3)
            )

    def test_missing_animation_output_preserves_source(self):
        self.model.document["animations"] = [{"samplers": [{"input": 0}]}]
        source = self.model.serialize_binary_model()
        self.assertIs(source, display_glb.compact(source))
