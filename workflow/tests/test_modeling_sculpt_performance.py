import json
import struct
import unittest

import numpy as np

from workflow.domains.modeling_studio import geometry, modeling, replay_brow


class SculptPerformanceTest(unittest.TestCase):
    def test_morph_matches_full_normals_even_at_unmoved_neighbors(self):
        rng = np.random.default_rng(68)
        points = rng.normal(size=(120, 3))
        faces = np.array([[i, i + 1, i + 2] for i in range(115)])
        base = modeling.calculate_vertex_normals(points, faces)
        for size in (0, 1, 12, 120):
            offsets = np.zeros_like(points)
            offsets[:size] = rng.normal(size=(size, 3))
            actual = replay_brow.morph_normal_delta(points, faces, base, offsets)
            expected = modeling.calculate_vertex_normals(points + offsets, faces) - base
            np.testing.assert_array_equal(actual, expected)

    def test_glb_encoding_preserves_all_binary_padding_lengths(self):
        for size in range(1, 9):
            model = geometry.StudioBinaryModel()
            model.binary.extend(range(size))
            actual = model.serialize_binary_model()
            document = json.dumps(model.document, separators=(",", ":")).encode()
            chunks = geometry.encode_binary_chunk(
                b"JSON", document, b" "
            ) + geometry.encode_binary_chunk(b"BIN\0", bytes(range(size)), b"\0")
            self.assertEqual(
                actual, struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks
            )

    def test_bounds_match_stored_components(self):
        model = geometry.StudioBinaryModel()
        for shape, width in geometry.GLB_ELEMENT_WIDTHS.items():
            values = np.arange(31 * width).reshape(31, width) / 7 - 1
            key = model.append_accessor_values(values, shape, include_value_bounds=True)
            stored = model.read_accessor_values(key)
            bounds = model.document["accessors"][key]
            self.assertEqual(bounds["min"], stored.min(0).tolist())
            self.assertEqual(bounds["max"], stored.max(0).tolist())
