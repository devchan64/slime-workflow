"""카메라 순서와 머리 이외의 자세를 고정하고 동공 미검출을 구별한다."""

import unittest

import numpy as np

from workflow.domains.modeling_studio import eye_review


class StudioEyeReviewTests(unittest.TestCase):
    def setUp(self):
        self.reference_project_record = {
            "cameraFit": {"views": [{"slot": view_slot_index} for view_slot_index in range(8)]},
            "poseFit": {
                "views": [
                    {"slot": view_slot_index, "angles": np.zeros((4, 2)).tolist()}
                    for view_slot_index in range(8)
                ]
            },
        }
        self.alignment_input_record = {
            "angles": np.zeros((8, 4, 2)).tolist(),
            "pupils": {"2": [[232, 84], None]},
        }

    def test_head_only_preserves_hidden_eye(self):
        self.alignment_input_record["angles"][2][3][0] = -9
        _, review_angle_sets, pupil_target_pairs = eye_review.validate_review_alignment(
            self.reference_project_record, self.alignment_input_record
        )
        self.assertEqual(review_angle_sets[:, 2, 3, 0].tolist(), [0, -9])
        self.assertEqual(pupil_target_pairs[2], [[232, 84], None])
        self.assertEqual(pupil_target_pairs[4], [None, None])

    def test_rejects_neck_rotation(self):
        self.alignment_input_record["angles"][0][2][0] = 1
        with self.assertRaises(ValueError):
            eye_review.validate_review_alignment(self.reference_project_record, self.alignment_input_record)

    def test_rejects_duplicate_slot(self):
        self.reference_project_record["cameraFit"]["views"][2]["slot"] = 1
        with self.assertRaises(ValueError):
            eye_review.validate_review_alignment(self.reference_project_record, self.alignment_input_record)

    def test_rejects_invalid_targets(self):
        for invalid_target_point in ([414, 2], [1, np.nan], None):
            self.alignment_input_record["pupils"]["2"][0] = invalid_target_point
            with self.assertRaises(ValueError):
                eye_review.validate_review_alignment(self.reference_project_record, self.alignment_input_record)

    def test_only_visible_eye_pixels_contribute(self):
        surface_color_image = np.zeros((3, 4, 3), dtype=np.uint8)
        visible_eye_mask = np.zeros((3, 4), dtype=bool)
        visible_eye_mask[1, 2] = True
        pupil_measurement_record = eye_review.measure_visible_pupil(
            surface_color_image, visible_eye_mask, [2, 1]
        )
        self.assertEqual(pupil_measurement_record["errorPx"], 0)
        surface_color_image[1, 2] = 255
        self.assertIsNone(
            eye_review.measure_visible_pupil(surface_color_image, visible_eye_mask, [2, 1])["errorPx"]
        )
        self.assertIsNone(
            eye_review.measure_visible_pupil(surface_color_image, ~visible_eye_mask, None)["errorPx"]
        )
