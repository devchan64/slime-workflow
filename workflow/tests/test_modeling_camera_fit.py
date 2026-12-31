"""카메라 역추정과 기존 고정 시점 평가의 독립성을 확인한다."""

import unittest

import numpy as np

from workflow.domains.modeling_studio import camera_fit, contract, modeling, service, silhouette


class StudioCameraFitTests(unittest.TestCase):
    def setUp(self):
        self.studio_binary_model = modeling.create_humanoid_model()
        self.world_vertex_positions, self.triangle_index_array, _ = silhouette.collect_world_geometry(
            self.studio_binary_model
        )

    def project_test_camera(self, camera_parameter_values):
        camera_vertex_positions = camera_fit.transform_camera_vertices(
            self.world_vertex_positions, 1, camera_parameter_values
        )
        return camera_fit.sample_camera_mask(camera_vertex_positions, self.triangle_index_array)

    def test_recovers_angles_scale_and_offset(self):
        original_model_bytes = self.studio_binary_model.serialize_binary_model()
        baseline_pixel_mask = self.project_test_camera(np.zeros(5))
        for expected_camera_values in ([-7, 5, -.02, 4, -3], [12, -8, .01, -2, 3]):
            with self.subTest(expected_camera_values=expected_camera_values):
                reference_pixel_mask = self.project_test_camera(expected_camera_values)
                fitted_camera_values, fitted_pixel_mask, fitted_iou_value = camera_fit.fit_camera_view(
                    self.world_vertex_positions, self.triangle_index_array, 1,
                    reference_pixel_mask, baseline_pixel_mask
                )
                self.assertGreater(fitted_iou_value, .99)
                self.assertEqual(fitted_iou_value, silhouette.calculate_mask_overlap(
                    reference_pixel_mask, fitted_pixel_mask
                ))
                np.testing.assert_allclose(fitted_camera_values, expected_camera_values, atol=.15)
                self.assertAlmostEqual(fitted_camera_values[2], expected_camera_values[2], delta=.002)
        self.assertEqual(original_model_bytes, self.studio_binary_model.serialize_binary_model())

    def test_exact_fit_empty_and_clipped_views(self):
        baseline_pixel_mask = self.project_test_camera(np.zeros(5))
        fitted_camera_values, _, fitted_iou_value = camera_fit.fit_camera_view(
            self.world_vertex_positions, self.triangle_index_array, 1, baseline_pixel_mask, baseline_pixel_mask
        )
        np.testing.assert_array_equal(fitted_camera_values, np.zeros(5))
        self.assertEqual(fitted_iou_value, 1)
        self.assertIsNone(self.project_test_camera([0, 0, 0, 500, 0]))
        with self.assertRaises(ValueError):
            camera_fit.fit_camera_view(self.world_vertex_positions, self.triangle_index_array, 1,
                                       np.zeros_like(baseline_pixel_mask), baseline_pixel_mask)

    def test_alignment_is_opt_in_and_requires_boolean(self):
        for request_payload_data in ({}, {"fitCamera": False}, {"fitCamera": True}):
            project_input_record = service.prepare_project_inputs(
                contract.EVALUATE_STUDIO_APPEARANCE, request_payload_data, {}, {"reference": b"sample"}
            )
            self.assertEqual(project_input_record.get("fitCamera", False),
                             request_payload_data.get("fitCamera", False))
        with self.assertRaises(ValueError):
            service.prepare_project_inputs(contract.EVALUATE_STUDIO_APPEARANCE, {"fitCamera": 1}, {},
                                           {"reference": b"sample"})
