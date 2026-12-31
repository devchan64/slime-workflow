import unittest

import numpy as np

from workflow.domains.modeling_studio import face_contour


class StudioFaceContourTests(unittest.TestCase):
    def test_independent_iris_material_is_not_a_second_face(self):
        self.assertEqual(face_contour.find_garam_face_index(["Garam · iris", "Garam · face"]), 1)
        self.assertEqual(face_contour.find_garam_face_index(["Garam · amber eyes"]), 0)
        self.assertIsNone(face_contour.find_garam_face_index(["Garam · iris"]))
        self.assertIsNone(face_contour.find_garam_face_index(["Garam · face", "Garam · amber eyes"]))

    def test_mirror_and_nose_shift(self):
        front_depth_map = np.zeros((620, 414))
        front_depth_map[99, 207] = .1
        face_pixel_mask = np.zeros_like(front_depth_map, dtype=bool)
        face_pixel_mask[85:126, 180:235] = True
        def read_axis_record():
            return face_contour.measure_face_symmetry(face_pixel_mask, front_depth_map, (207,311,583), {})
        self.assertEqual(read_axis_record()["mirrorMeanMm"], 0)
        front_depth_map[99, 210] = .12
        self.assertEqual(read_axis_record()["noseFromCheeksPx"], 3)
        self.assertGreater(read_axis_record()["mirrorMeanMm"], 0)
        face_pixel_mask[99, 210] = False
        self.assertEqual(read_axis_record()["mirrorMeanMm"], 0)

    def test_profile_and_missing_rows(self):
        reference_pixel_mask = np.zeros((620, 414), bool)
        reference_pixel_mask[85:120, 166:245] = True
        reference_pixel_mask[96, 245:249] = True
        shifted_pixel_mask = np.roll(reference_pixel_mask, (4, -2), axis=(0,1))
        nose_error_record = face_contour.measure_profile_nose(
            reference_pixel_mask, shifted_pixel_mask, (207,311,583), 1
        )
        self.assertEqual(nose_error_record["tip"]["delta"], [-2,4])
        shifted_pixel_mask[99] = False
        self.assertIsNone(face_contour.measure_profile_nose(
            reference_pixel_mask, shifted_pixel_mask, (207,311,583), 1
        ))

    def test_jaw_and_unregistered_reference(self):
        face_pixel_mask = np.zeros((620,414), bool)
        self.assertIsNone(face_contour.measure_jaw_boundary(face_pixel_mask, (207,311,583), 0))
        face_pixel_mask[90:126, 180:236] = True
        jaw_error_record = face_contour.measure_jaw_boundary(face_pixel_mask, (207,311,583), 0)
        self.assertGreater(jaw_error_record["p95Px"], jaw_error_record["meanPx"])
        self.assertIsNone(face_contour.evaluate_face_contours([], None, b"unknown", [], {}))


class StudioMirrorEditTests(unittest.TestCase):
    def test_cut_shares_crossing_edges(self):
        from workflow.domains.modeling_studio.symmetry import cut_source_triangles
        source_vertex_values = np.array([[-1,0,0], [1,0,0], [1,1,0], [-1,1,0]])
        source_triangle_values = np.array([[0,1,2], [0,2,3]])
        for source_side_sign in (1,-1):
            vertex_source_list, cut_triangle_indices = cut_source_triangles(
                source_vertex_values, source_triangle_values, source_side_sign
            )
            self.assertEqual(vertex_source_list.count((0,2,0.5)), 1)
            self.assertEqual(len(cut_triangle_indices), 3)

    def test_mirror_skin_and_hair_protection(self):
        from workflow.domains.modeling_studio import modeling, geometry
        for source_side_sign in (1,-1):
            studio_binary_model = modeling.create_humanoid_model()
            mesh_node_index, *_ = next(studio_binary_model.collect_mesh_parts())
            mirror_edit_record = dict(operation="mirror", part=0, sourceSign=source_side_sign)
            modeling.edit_studio_model(studio_binary_model, mirror_edit_record)
            edited_studio_model = geometry.parse_binary_model(studio_binary_model.serialize_binary_model())
            _, mesh_part_record, vertex_position_array, triangle_index_array = next(edited_studio_model.collect_mesh_parts())
            np.testing.assert_allclose(vertex_position_array[:,0].sum(dtype=float), 0, atol=1e-6)
            vertex_weight_array = edited_studio_model.read_accessor_values(mesh_part_record["attributes"]["WEIGHTS_0"])
            np.testing.assert_allclose(vertex_weight_array.sum(1), 1, atol=1e-6)
            self.assertLess(triangle_index_array.max(), len(vertex_position_array))
            edited_studio_model.nodes[mesh_node_index]["name"] = "Hair and ears"
            with self.assertRaises(ValueError):
                modeling.edit_studio_model(edited_studio_model, mirror_edit_record)
