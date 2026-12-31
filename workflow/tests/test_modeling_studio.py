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
