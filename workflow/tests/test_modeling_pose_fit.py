"""원화별 임시 본 회전과 저장 요청을 검증한다."""

import unittest
import numpy as np

from workflow.domains.modeling_studio import contract, modeling, pose_fit, service, silhouette


class StudioPoseFitTests(unittest.TestCase):
    def test_pose_request_is_opt_in(self):
        for pose_request_value in (True, False):
            project_input_record = service.prepare_project_inputs(
                contract.EVALUATE_STUDIO_APPEARANCE, {"fitPose": pose_request_value}, {}, {"reference": b"test"}
            )
            self.assertEqual(project_input_record.get("fitPose", False), pose_request_value)
            self.assertEqual(project_input_record.get("fitCamera", False), pose_request_value)
        with self.assertRaises(ValueError):
            service.prepare_project_inputs(contract.EVALUATE_STUDIO_APPEARANCE, {"fitPose": "yes"}, {},
                                           {"reference": b"test"})

    def test_joints_independent_and_model_preserved(self):
        studio_binary_model = modeling.create_humanoid_model()
        original_model_bytes = studio_binary_model.serialize_binary_model()
        pose_joint_indices = pose_fit.resolve_pose_joints(studio_binary_model)
        camera_view_record = dict(slot=0, yaw=0, elevation=0, scale=1, offsetX=0, offsetY=0)
        original_vertex_positions = silhouette.collect_world_geometry(studio_binary_model)[0]
        for joint_table_index in range(4):
            local_angle_values = np.zeros((4, 2))
            local_angle_values[joint_table_index, 0] = 5
            rotated_vertex_positions = pose_fit.project_pose_vertices(
                studio_binary_model, pose_joint_indices, local_angle_values, camera_view_record
            )
            self.assertGreater(abs(rotated_vertex_positions - original_vertex_positions).max(), .001)
        np.testing.assert_allclose(pose_fit.project_pose_vertices(
            studio_binary_model, pose_joint_indices, np.zeros((4, 2)), camera_view_record
        ), original_vertex_positions, atol=1e-8)
        self.assertEqual(studio_binary_model.serialize_binary_model(), original_model_bytes)
        studio_binary_model.names.pop("Neck")
        with self.assertRaises(ValueError):
            pose_fit.resolve_pose_joints(studio_binary_model)

    def test_search_accepts_only_improvements(self):
        initial_angle_values = np.zeros((4, 2))
        expected_angle_values = initial_angle_values.copy()
        expected_angle_values[0, 0] = 3
        expected_angle_values[1, 0] = -2
        expected_angle_values[2, 1] = 2
        expected_angle_values[3, 0] = 8
        def evaluate_candidate_angles(candidate_angle_values):
            return -np.linalg.norm(candidate_angle_values - expected_angle_values)
        fitted_angle_values = pose_fit.search_local_rotations(
            initial_angle_values, pose_fit.BODY_SEARCH_STEPS + pose_fit.FACE_SEARCH_STEPS, evaluate_candidate_angles
        )
        np.testing.assert_equal(fitted_angle_values, expected_angle_values)
        np.testing.assert_equal(initial_angle_values, np.zeros((4,2)))
