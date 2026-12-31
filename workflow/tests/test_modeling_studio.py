"""제작 파일과 GPU 작업을 건드리지 않고 새 임시 프로젝트에서 계약을 검사한다."""

import base64
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from workflow.common.management_gateway import resolve_management_command
from workflow.domains.modeling_studio import contract, service
from workflow.domains.modeling_studio.animation import bake_studio_animation
from workflow.domains.modeling_studio.geometry import parse_binary_model
from workflow.domains.modeling_studio.modeling import create_humanoid_model, DEFAULT_BODY_JOINTS
from workflow.domains.modeling_studio.silhouette import collect_world_geometry
from workflow.domains.modeling_studio.trajectory import apply_curve_interval, predict_weapon_track
from workflow.domains.modeling_studio.validation import intersect_blade_triangles


class StudioProjectTests(unittest.TestCase):
    def setUp(self):
        project_temp_directory = tempfile.TemporaryDirectory()
        self.addCleanup(project_temp_directory.cleanup)
        self.project_storage_root = Path(project_temp_directory.name)
        self.enterContext(patch.object(contract, "STUDIO_PROJECT_ROOT", self.project_storage_root))
        self.request_project_command("studio-create")

    def request_project_command(self, command_name_value, **payload):
        return service.execute_studio_command(command_name_value, dict(project="가람", **payload))

    def read_revision_file(self, kind, revision):
        result = self.request_project_command("studio-file", kind=kind, revision=revision)
        return base64.b64decode(result["data"])

    def test_gateway_registration_and_paths(self):
        for command_name_value in contract.STUDIO_COMMAND_NAMES:
            self.assertEqual(
                resolve_management_command("modeling-studio", command_name_value, {}),
                ("POST", "/modeling-studio/" + command_name_value),
            )
        for name in ["../가람", "a/b", "", None]:
            with self.assertRaises(ValueError):
                service.execute_studio_command("studio-create", dict(project=name))
        with self.assertRaises(ValueError):
            service.execute_studio_command("studio-create", dict(project="실패", model="AA=="))
        self.assertEqual(
            self.request_project_command("studio-list")["projects"], [dict(project="가람", revision=1)]
        )

    def test_restore_stale_and_bad_inputs(self):
        original_model_bytes = self.read_revision_file("model", 1)
        original_triangle_count = self.request_project_command("studio-read")["structure"]["triangles"]
        for edit in [
            dict(operation="reduce", part=-1, cell=0.02),
            dict(operation="pose", node="Hips", position=[np.nan, 1, 0]),
        ]:
            with self.assertRaises(ValueError):
                self.request_project_command("studio-model", base=1, edit=edit)
        self.request_project_command("studio-model", base=1, edit=dict(operation="reduce", part=0, cell=0.028))
        self.assertLess(
            self.request_project_command("studio-read")["structure"]["triangles"], original_triangle_count
        )
        with self.assertRaisesRegex(ValueError, "리비전"):
            self.request_project_command("studio-restore", base=1, target=1)
        self.request_project_command("studio-restore", base=2, target=1)
        self.assertEqual(original_model_bytes, self.read_revision_file("model", 3))
        self.assertEqual(self.request_project_command("studio-read")["revisions"], [1, 2, 3])
        (self.project_storage_root / "가람/r3/model.glb").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "해시"):
            self.read_revision_file("model", 3)
        self.assertEqual(original_model_bytes, self.read_revision_file("model", 1))

    def test_new_rig_and_equipment_keep_body(self):
        create_result_data = service.execute_studio_command(
            "studio-create",
            dict(
                project="인체",
                primitive=dict(
                    name="Torso",
                    operation="primitive",
                    shape="sphere",
                    size=[0.5, 0.5, 0.3],
                    position=[0, 1, 0],
                ),
            ),
        )
        self.assertEqual(create_result_data["revision"], 1)
        for index, operation in enumerate(["bind", "equip"], 1):
            service.execute_studio_command(
                "studio-model", dict(project="인체", base=index, edit=dict(operation=operation))
            )
            current_model_file = self.project_storage_root / f"인체/r{index + 1}/model.glb"
            current_model_data = parse_binary_model(current_model_file.read_bytes())
            current_body_positions = collect_world_geometry(current_model_data)[0]
            if index == 1:
                initial_body_positions = current_body_positions
            else:
                np.testing.assert_allclose(initial_body_positions, current_body_positions)
                self.assertIn("BladeTip", current_model_data.names)

    def test_motion_revision_keeps_original_and_auto(self):
        source_joint_track = np.tile(DEFAULT_BODY_JOINTS, (6, 1, 1))
        source_joint_track[:, :, 2] += np.arange(6)[:, None] * 0.03
        preview_result_data = dict(joints=source_joint_track.tolist(), fps=20)
        with patch.object(service, "execute_animation_command", return_value=preview_result_data):
            self.request_project_command("studio-motion", base=1, job="원본")
        source_track_data = json.loads(self.read_revision_file("tracks", 2))
        with self.assertRaises(ValueError):
            self.request_project_command("studio-curve", base=2, curve=dict(start=1, end=7, smooth=2))
        distant_target_key = dict(frame=3, center=[3, 2, 5], direction=[0, 0, 1])
        curve_data_record = dict(start=1, end=5, keys=[distant_target_key])
        result = self.request_project_command("studio-curve", base=2, curve=curve_data_record, fit=False)
        self.assertLess(result["metrics"]["final"]["both"], 6)
        result = self.request_project_command("studio-curve", base=3, fit=True)
        self.assertGreater(result["metrics"]["reachMaxCm"], 100)
        self.assertEqual(result["metrics"]["footDriftMm"], 0.0)
        edited_track_data = json.loads(self.read_revision_file("tracks", 4))
        for key in ("auto", "body", "source"):
            self.assertEqual(source_track_data[key], edited_track_data[key])
        np.testing.assert_allclose(edited_track_data["source"], source_joint_track, atol=1e-6)
        self.assertEqual(self.read_revision_file("motion", 4), self.read_revision_file("motion", 2))
        self.assertEqual(
            self.request_project_command("studio-trajectory", start=2, end=3)["frames"][1]["frame"], 3
        )
        baked_binary_model = parse_binary_model(self.read_revision_file("baked", 4))
        self.assertEqual(
            [clip["name"] for clip in baked_binary_model.document["animations"]],
            list(contract.STUDIO_CLIP_NAMES),
        )
        for clip in baked_binary_model.document["animations"]:
            for sampler in clip["samplers"]:
                np.testing.assert_allclose(
                    baked_binary_model.read_accessor_values(sampler["input"]).ravel(), np.arange(6) / 20
                )
                self.assertTrue(np.isfinite(baked_binary_model.read_accessor_values(sampler["output"])).all())

    def test_uncertain_crossing_does_not_swap_grips(self):
        source_joint_track = np.tile(DEFAULT_BODY_JOINTS, (5, 1, 1))
        source_joint_track[2, 21] = source_joint_track[2, 20] + [0.01, 0, 0]
        grip_axis_vector = np.array([0.0, 0.0, 1.0])
        centers, rotations, review = predict_weapon_track(
            source_joint_track, source_joint_track[:, 20:22], np.eye(3), grip_axis_vector
        )
        self.assertIn(3, review["uncertain"])
        np.testing.assert_allclose(rotations @ grip_axis_vector, np.tile([-1.0, 0.0, 0.0], (5, 1)), atol=1e-8)
        original_center_values = centers.copy()
        apply_curve_interval(
            centers,
            rotations,
            dict(start=1, end=5, keys=[dict(frame=3, direction=[0, 1, 0], roll=15)]),
            grip_axis_vector,
        )
        np.testing.assert_allclose(rotations[2] @ grip_axis_vector, [0, 1, 0], atol=1e-8)
        np.testing.assert_allclose(original_center_values[[0, 4]], centers[[0, 4]])
        for invalid in [np.full((4, 22, 3), np.nan), np.empty((4, 21, 3)), np.zeros((3, 22, 3))]:
            with self.assertRaises(ValueError):
                bake_studio_animation(create_humanoid_model(), invalid, [], {}, True)

    def test_segment_intersects_only_between_guard_and_tip(self):
        triangle_vertex_array = np.array([[-1, -1, 0], [1, -1, 0], [0, 1, 0]], float)
        triangle_index_array = np.array([[0, 1, 2]])
        blade_start_point = np.array([0.0, 0.0, -1.0])
        for end_depth, expected_count in [(1.0, 1), (-0.2, 0)]:
            contacts = intersect_blade_triangles(
                triangle_vertex_array, triangle_index_array, blade_start_point, np.array([0, 0, end_depth])
            )
            self.assertEqual(len(contacts), expected_count)

    def test_opposite_view_bound_and_failed_reference(self):
        from workflow.domains.modeling_studio.silhouette import compare_reference_views

        full_view_mask = np.zeros((620, 414), dtype=bool)
        full_view_mask[140:480, 140:275] = True
        hollow_view_mask = full_view_mask.copy()
        hollow_view_mask[200:420, 165:248] = False
        projected_view_masks = [full_view_mask] * 8
        report, _ = compare_reference_views(projected_view_masks, projected_view_masks)
        self.assertEqual(report["target"], 0.95)
        self.assertTrue(report["passed"])
        report, _ = compare_reference_views(projected_view_masks, [full_view_mask] * 4 + [hollow_view_mask] * 4)
        self.assertLessEqual(report["mean"], report["alignedBound"] + 1e-9)
        self.assertLess(report["alignedBound"], report["target"])
        self.assertFalse(report["passed"])
        for command, payload in [("studio-silhouette", dict(reference="AA==")), ("studio-optimize", {})]:
            with self.assertRaises(ValueError):
                self.request_project_command(command, base=1, **payload)
        self.assertEqual(self.request_project_command("studio-read")["revisions"], [1])

    def test_brush_weight_normalization_and_rejected_keys(self):
        for base, edit in enumerate(
            [
                dict(operation="sculpt", delta=[0.002, 0, 0]),
                dict(operation="weight", bone="Head", strength=0.7),
            ],
            1,
        ):
            edit.update(part=0, center=[0, 1.52, 0], radius=0.15)
            self.request_project_command("studio-model", base=base, edit=edit)
        edited_body_model = parse_binary_model(self.read_revision_file("model", 3))
        mesh_attribute_record = next(iter(edited_body_model.collect_mesh_parts()))[1]["attributes"]
        current_vertex_weights = edited_body_model.read_accessor_values(mesh_attribute_record["WEIGHTS_0"])
        np.testing.assert_allclose(current_vertex_weights.sum(1), 1.0, atol=1e-6)
        for invalid_key in [
            dict(frame=2),
            dict(frame=True, center=[1, 1, 1]),
            dict(frame=2, rotation=[0, 0, 0, 1], direction=[1, 0, 0]),
        ]:
            with self.assertRaises(ValueError):
                apply_curve_interval(
                    np.zeros((4, 3)),
                    np.tile(np.eye(3), (4, 1, 1)),
                    dict(start=1, end=4, keys=[invalid_key]),
                    np.array([0.0, 0.0, 1.0]),
                )


class AppearanceEvaluationTests(unittest.TestCase):
    def test_frontmost_triangle_wins_in_either_order(self):
        from workflow.domains.modeling_studio.appearance import visible_triangle_samples

        projected_vertex_array = np.array(
            [[1, 1, 0], [6, 1, 0], [1, 6, 0], [1, 1, 1], [6, 1, 1], [1, 6, 1]], float
        )
        triangle_index_array = np.arange(6).reshape(2, 3)
        for expected_face_index, ordered_triangle_indices in enumerate(
            (triangle_index_array[::-1], triangle_index_array)
        ):
            mesh_depth_views = []
            visible_face_indices, visible_weight_values = visible_triangle_samples(
                projected_vertex_array,
                ordered_triangle_indices,
                depth_view_list=mesh_depth_views,
            )
            self.assertEqual(mesh_depth_views[0][2, 2], 1.0)
            self.assertTrue(np.isnan(mesh_depth_views[0][0, 0]))
            self.assertEqual(visible_face_indices[2, 2], expected_face_index)
            self.assertEqual(visible_face_indices[0, 0], -1)
            np.testing.assert_allclose(visible_weight_values[2, 2], [0.6, 0.2, 0.2])

    def test_default_depth_profile_matches_garam_benchmark(self):
        from workflow.domains.modeling_studio import reference_depth

        self.assertEqual(reference_depth.DEFAULT_DEPTH_MODEL, "da3-mono-large")
        self.assertIs(
            reference_depth.DEPTH_MODEL_PROFILES[reference_depth.DEFAULT_DEPTH_MODEL][0],
            reference_depth.prepare_mono_estimator,
        )
        self.assertIs(
            reference_depth.DEPTH_MODEL_PROFILES["v2-small"][1],
            reference_depth.infer_relative_depth,
        )
        self.assertEqual(reference_depth.calculate_mono_size(620, 414), (350, 518))
        self.assertEqual(reference_depth.calculate_mono_size(160, 160), (518, 518))

    def test_depth_order_ignores_scale_and_rejects_flat_inputs(self):
        from workflow.domains.modeling_studio.depth_review import compare_depth_ranks

        reference_depth_map = np.arange(100).reshape(10, 10)
        shared_pixel_mask = np.ones_like(reference_depth_map, dtype=bool)
        for depth_scale_factor in (1, -1):
            mesh_depth_map = 15 + reference_depth_map * depth_scale_factor
            self.assertAlmostEqual(
                compare_depth_ranks(reference_depth_map, mesh_depth_map, shared_pixel_mask),
                depth_scale_factor,
            )
        self.assertIsNone(
            compare_depth_ranks(reference_depth_map, shared_pixel_mask.astype(float), shared_pixel_mask)
        )
        self.assertIsNone(compare_depth_ranks(reference_depth_map, reference_depth_map, ~shared_pixel_mask))

    def test_identical_views_and_independent_silhouette_target(self):
        from workflow.domains.modeling_studio.appearance import summarize_appearance_scores

        model_pixel_mask = np.zeros((620, 414), bool)
        model_pixel_mask[20:600, 139:275] = True
        model_color_image = np.full((620, 414, 3), 255, np.uint8)
        model_color_image[model_pixel_mask] = 95
        comparison_view_list = [
            (model_color_image, model_color_image, model_pixel_mask, model_pixel_mask, None)
        ] * 8
        appearance_score_data = summarize_appearance_scores(dict(views=[0.94] * 8), comparison_view_list)
        self.assertEqual(
            appearance_score_data["weights"],
            dict(silhouette=0.35, face=0.20, hair=0.15, clothing=0.15, color=0.10, proportion=0.05),
        )
        self.assertEqual(
            [
                view_table_index
                for view_table_index, component_score_record in enumerate(appearance_score_data["views"])
                if "face" in component_score_record
            ],
            [0, 1, 7],
        )
        self.assertAlmostEqual(appearance_score_data["total"], 0.979)
        self.assertLess(appearance_score_data["components"]["silhouette"], contract.SILHOUETTE_TARGET_IOU)

    def test_selected_primitive_gets_independent_material(self):
        from workflow.domains.modeling_studio.appearance import refine_surface_color

        studio_binary_model = create_humanoid_model()
        selected_mesh_record = dict(material=0)
        shared_mesh_record = dict(material=0)
        original_material_bytes = json.dumps(studio_binary_model.document["materials"][0])
        reference_color_image = np.full((12, 12, 3), 110, np.uint8)
        model_color_image = np.full_like(reference_color_image, 140)
        shared_pixel_mask = np.ones((12, 12), bool)
        visible_part_indices = np.zeros((12, 12), int)
        visible_part_indices[:6] = 1
        surface_edit_result = refine_surface_color(
            studio_binary_model,
            [(shared_mesh_record, None, None), (selected_mesh_record, None, None)],
            [
                (
                    reference_color_image,
                    model_color_image,
                    shared_pixel_mask,
                    shared_pixel_mask,
                    visible_part_indices,
                )
            ],
            1,
        )
        self.assertEqual(surface_edit_result["samples"], 72)
        self.assertEqual(shared_mesh_record["material"], 0)
        self.assertNotEqual(selected_mesh_record["material"], 0)
        self.assertEqual(json.dumps(studio_binary_model.document["materials"][0]), original_material_bytes)
        self.assertLess(surface_edit_result["updated"][0], surface_edit_result["previous"][0])


class StudioWorkspaceTests(unittest.TestCase):
    def test_mesh_material_acceptance_and_unchanged_baseline(self):
        from workflow.domains.modeling_studio.improvement import accept_improvement_step

        original_score_record = dict(total=0.65, components=dict(silhouette=0.93))
        for new_total_value, new_overlap_value, expected_acceptance_flag in [
            (0.66, 0.93, True),
            (0.65, 0.94, False),
            (0.64, 0.95, False),
            (0.7, 0.929, False),
        ]:
            candidate_score_record = dict(total=new_total_value, components=dict(silhouette=new_overlap_value))
            self.assertEqual(
                accept_improvement_step(original_score_record, candidate_score_record), expected_acceptance_flag
            )

    def test_flat_face_and_edge_agreement(self):
        from workflow.domains.modeling_studio.features import estimate_face_features, measure_edge_agreement

        blank_gray_image = np.zeros((620, 414), np.float32)
        missing_feature_boxes = estimate_face_features(blank_gray_image, (207, 310, 580))
        self.assertTrue(
            all(feature_box_values is None for feature_box_values in missing_feature_boxes.values())
        )
        empty_edge_mask = blank_gray_image > 1
        self.assertIsNone(measure_edge_agreement(empty_edge_mask, empty_edge_mask))
        empty_edge_mask[0:10, 40] = True
        self.assertEqual(measure_edge_agreement(empty_edge_mask, np.roll(empty_edge_mask, 1, axis=1)), 1)
        self.assertEqual(measure_edge_agreement(empty_edge_mask, np.roll(empty_edge_mask, 5, axis=1)), 0)

    def test_ground_contacts_keep_original_and_automatic_tracks(self):
        from workflow.domains.modeling_studio.contact import calculate_foot_offsets

        source_joint_values = np.tile(DEFAULT_BODY_JOINTS, (6, 1, 1))
        source_joint_values[:, :, 0] += np.arange(6)[:, None] * 0.015
        original_joint_values = source_joint_values.copy()
        ankle_world_points = source_joint_values[:, 7]
        contact_offset_track, contact_frame_mask = calculate_foot_offsets(
            ankle_world_points, source_joint_values[:, 10]
        )
        self.assertTrue(contact_frame_mask.all())
        self.assertLess(np.ptp((ankle_world_points + contact_offset_track)[:, 0]), 1.0e-6)
        previous_track_record, _ = bake_studio_animation(
            create_humanoid_model(), source_joint_values, [], {}, True
        )
        edited_track_record, edited_motion_metrics = bake_studio_animation(
            create_humanoid_model(), source_joint_values, [], {}, True, dict(feet=True)
        )
        self.assertEqual(previous_track_record["auto"], edited_track_record["auto"])
        self.assertEqual(previous_track_record["source"], edited_track_record["source"])
        self.assertGreater(edited_motion_metrics["footDriftMm"], 0.0)
        np.testing.assert_array_equal(source_joint_values, original_joint_values)
        for invalid_contact_record in (dict(fingers=True), dict(radius=-1), dict(feet=1)):
            with self.assertRaises(ValueError):
                bake_studio_animation(
                    create_humanoid_model(), source_joint_values, [], {}, True, invalid_contact_record
                )
