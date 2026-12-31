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
