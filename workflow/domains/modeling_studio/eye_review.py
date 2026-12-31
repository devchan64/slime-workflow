"""단일 스킨의 독립 안구 두 개를 같은 원화 좌표에서 교차 검수한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from . import appearance, camera_fit, contract, geometry, pose_fit, silhouette

INPUT_PATH_NAMES = (
    "project_revision_directory",
    "baseline_model_path",
    "candidate_model_path",
    "alignment_input_path",
)
INDEPENDENT_EYE_BONES = ("Eye_R", "Eye_L")
REFERENCE_VIEW_COUNT = len(silhouette.DIRECTION_PROJECTION_AXES)
REFERENCE_FRAME_SIZE = (silhouette.FRAME_PIXEL_WIDTH, silhouette.FRAME_PIXEL_HEIGHT)
DARK_RED_LIMIT = 112
MODEL_FILE_FIELD = "model"
REFERENCE_FILE_FIELD = "reference"
EYE_REVIEW_STAGES = (("baseline", 0, 0), ("rotationOnly", 0, 1), ("geometryOnly", 1, 0), ("combined", 1, 1))


def validate_review_alignment(studio_project_record, alignment_input_record):
    camera_view_records = studio_project_record[camera_fit.CAMERA_REPORT_FIELD]["views"]
    pose_view_records = studio_project_record[pose_fit.POSE_REPORT_FIELD]["views"]
    for direction_view_records in (camera_view_records, pose_view_records):
        if [direction_view_record["slot"] for direction_view_record in direction_view_records] != list(
            range(REFERENCE_VIEW_COUNT)
        ):
            raise ValueError("카메라와 자세는 원화 순서대로 8방향이 필요합니다.")
    pose_angle_sets = np.asarray(
        [
            [direction_view_record["angles"] for direction_view_record in pose_view_records],
            alignment_input_record["angles"],
        ],
        dtype=float,
    )
    if (
        pose_angle_sets.shape != (2, REFERENCE_VIEW_COUNT, len(pose_fit.POSE_JOINT_NAMES), 2)
        or not np.isfinite(pose_angle_sets).all()
    ):
        raise ValueError("각 방향의 골반·가슴·목·머리 회전값을 확인하세요.")
    if not np.array_equal(pose_angle_sets[0, :, :-1], pose_angle_sets[1, :, :-1]):
        raise ValueError("머리 이외의 회전이 변경되어 효과를 분리할 수 없습니다.")
    pupil_target_pairs = [[None, None] for _ in camera_view_records]
    for direction_slot_index, eye_target_pair in alignment_input_record["pupils"].items():
        if direction_slot_index not in map(str, range(REFERENCE_VIEW_COUNT)) or len(eye_target_pair) != 2:
            raise ValueError("방향별 캐릭터 오른눈·왼눈 순서로 입력하세요.")
        for target_pixel_point in eye_target_pair:
            if target_pixel_point is not None:
                target_pixel_values = np.asarray(target_pixel_point, dtype=float)
                if (
                    target_pixel_values.shape != (2,)
                    or not ((target_pixel_values >= 0) & (target_pixel_values < REFERENCE_FRAME_SIZE)).all()
                ):
                    raise ValueError("원화 동공 좌표가 프레임 범위를 벗어났습니다.")
        pupil_target_pairs[int(direction_slot_index)] = eye_target_pair
    if not any(
        target_pixel_point is not None
        for eye_target_pair in pupil_target_pairs
        for target_pixel_point in eye_target_pair
    ):
        raise ValueError("보이는 동공의 원화 기준점이 필요합니다.")
    return camera_view_records, pose_angle_sets, pupil_target_pairs


def prepare_eye_surface(studio_binary_model, source_mesh_parts):
    """눈 본에 완전 귀속된 삼각형을 구분한다. 텍스처와 원본 메시는 그대로 둔다."""
    model_skin_records = studio_binary_model.document["skins"]
    if len(model_skin_records) != 1 or not all(
        eye_bone_name in studio_binary_model.names for eye_bone_name in INDEPENDENT_EYE_BONES
    ):
        raise ValueError("단일 스킨과 독립 눈 본 두 개가 필요합니다.")
    eye_joint_indices = [
        model_skin_records[0]["joints"].index(studio_binary_model.names[eye_bone_name])
        for eye_bone_name in INDEPENDENT_EYE_BONES
    ]
    vertex_attribute_groups, surface_texture_images, vertex_label_groups = [], [], []
    eye_surface_labels = [None, None]
    for mesh_part_record, vertex_position_array, _ in source_mesh_parts:
        surface_attribute_values, part_texture_image = appearance.load_surface_attributes(
            studio_binary_model, mesh_part_record, vertex_position_array
        )
        vertex_attribute_groups.append(surface_attribute_values)
        vertex_label_indices = np.full(len(vertex_position_array), len(surface_texture_images), dtype=int)
        surface_texture_images.append(part_texture_image)
        part_attribute_fields = mesh_part_record["attributes"]
        if geometry.VERTEX_JOINT_FIELD in part_attribute_fields:
            vertex_joint_indices = studio_binary_model.read_accessor_values(
                part_attribute_fields[geometry.VERTEX_JOINT_FIELD]
            )
            vertex_weight_values = studio_binary_model.read_accessor_values(
                part_attribute_fields[geometry.VERTEX_WEIGHT_FIELD]
            )
            for eye_side_index, eye_joint_index in enumerate(eye_joint_indices):
                eye_vertex_mask = np.any(
                    (vertex_joint_indices == eye_joint_index) & np.isclose(vertex_weight_values, 1), axis=1
                )
                if eye_vertex_mask.any():
                    if eye_surface_labels[eye_side_index] is not None:
                        raise ValueError("눈마다 한 메시 파트에 귀속된 안구가 필요합니다.")
                    eye_surface_labels[eye_side_index] = len(surface_texture_images)
                    vertex_label_indices[eye_vertex_mask] = len(surface_texture_images)
                    surface_texture_images.append(part_texture_image)
        vertex_label_groups.append(vertex_label_indices)
    if None in eye_surface_labels:
        raise ValueError("눈 본에 완전히 귀속된 안구 정점이 없습니다.")
    return (
        np.vstack(vertex_attribute_groups),
        surface_texture_images,
        np.concatenate(vertex_label_groups),
    ), eye_surface_labels


def measure_visible_pupil(surface_color_image, visible_eye_mask, target_pixel_point):
    """가람의 어두운 동공을 근사한다. 미검출과 원화 가림은 0px로 집계하지 않는다."""
    pixel_row_indices, pixel_column_indices = np.nonzero(visible_eye_mask)
    dark_pixel_weights = (
        np.maximum(
            0, DARK_RED_LIMIT - surface_color_image[pixel_row_indices, pixel_column_indices, 0].astype(float)
        )
        ** 2
    )
    pupil_center_point = (
        np.average(
            np.column_stack((pixel_column_indices, pixel_row_indices)), weights=dark_pixel_weights, axis=0
        )
        if dark_pixel_weights.sum()
        else None
    )
    pupil_error_pixels = (
        None
        if pupil_center_point is None or target_pixel_point is None
        else float(np.linalg.norm(pupil_center_point - target_pixel_point))
    )
    return {
        "area": len(pixel_column_indices),
        "target": target_pixel_point,
        "center": None if pupil_center_point is None else pupil_center_point.tolist(),
        "errorPx": pupil_error_pixels,
    }


def evaluate_review_stage(
    studio_binary_model, camera_view_records, pose_angle_sets, pupil_target_pairs, reference_view_records
):
    _, mesh_triangle_indices, source_mesh_parts = silhouette.collect_world_geometry(studio_binary_model)
    surface_render_inputs, eye_surface_labels = prepare_eye_surface(studio_binary_model, source_mesh_parts)
    pose_joint_indices = pose_fit.resolve_pose_joints(studio_binary_model)
    direction_view_records = []
    for direction_slot_index, camera_view_record in enumerate(camera_view_records):
        vertex_position_array = pose_fit.project_pose_vertices(
            studio_binary_model, pose_joint_indices, pose_angle_sets[direction_slot_index], camera_view_record
        )
        model_pixel_mask = camera_fit.sample_camera_mask(vertex_position_array, mesh_triangle_indices)
        reference_pixel_mask = reference_view_records[direction_slot_index][2]
        if not model_pixel_mask.any() or not reference_pixel_mask.any():
            raise ValueError("비어 있는 실루엣은 비교할 수 없습니다.")
        surface_color_image, pixel_surface_labels = appearance.render_surface_view(
            vertex_position_array, mesh_triangle_indices, camera_fit.FRONT_CAMERA_AXIS, *surface_render_inputs
        )
        eye_measurement_records = [
            measure_visible_pupil(
                surface_color_image, pixel_surface_labels == eye_surface_label, target_pixel_point
            )
            for eye_surface_label, target_pixel_point in zip(
                eye_surface_labels, pupil_target_pairs[direction_slot_index]
            )
        ]
        visible_target_errors = [
            eye_measurement_record["errorPx"]
            for eye_measurement_record in eye_measurement_records
            if eye_measurement_record["target"] is not None
        ]
        mean_error_pixels = (
            float(np.mean(visible_target_errors))
            if visible_target_errors and None not in visible_target_errors
            else None
        )
        direction_view_records.append(
            {
                "slot": direction_slot_index,
                "iou": silhouette.calculate_mask_overlap(model_pixel_mask, reference_pixel_mask),
                "eyes": eye_measurement_records,
                "meanErrorPx": mean_error_pixels,
            }
        )
    mean_overlap_value = float(
        np.mean([direction_view_record["iou"] for direction_view_record in direction_view_records])
    )
    return {
        "views": direction_view_records,
        "meanIoU": mean_overlap_value,
        "silhouettePassed": mean_overlap_value >= contract.SILHOUETTE_TARGET_IOU,
    }


def review_eye_alignment(
    project_revision_directory, baseline_model_path, candidate_model_path, alignment_input_path
):
    studio_project_record = json.loads(
        (project_revision_directory / contract.STUDIO_METADATA_FILE).read_bytes()
    )
    alignment_input_bytes = alignment_input_path.read_bytes()
    camera_view_records, pose_angle_sets, pupil_target_pairs = validate_review_alignment(
        studio_project_record, json.loads(alignment_input_bytes)
    )
    revision_file_inputs = {}
    for revision_file_field in (MODEL_FILE_FIELD, REFERENCE_FILE_FIELD):
        revision_file_bytes = (
            project_revision_directory / contract.STUDIO_FILE_NAMES[revision_file_field]
        ).read_bytes()
        if (
            hashlib.sha256(revision_file_bytes).hexdigest()
            != studio_project_record["files"][revision_file_field]
        ):
            raise ValueError("정합 기준 리비전의 파일 해시가 다릅니다.")
        revision_file_inputs[revision_file_field] = revision_file_bytes
    _, reference_view_records, _ = appearance.collect_comparison_views(
        geometry.parse_binary_model(revision_file_inputs[MODEL_FILE_FIELD]),
        revision_file_inputs[REFERENCE_FILE_FIELD],
    )
    model_file_inputs = [baseline_model_path.read_bytes(), candidate_model_path.read_bytes()]
    comparison_binary_models = [
        geometry.parse_binary_model(revision_file_bytes) for revision_file_bytes in model_file_inputs
    ]
    review_stage_results = {
        review_stage_name: evaluate_review_stage(
            comparison_binary_models[model_input_index],
            camera_view_records,
            pose_angle_sets[pose_input_index],
            pupil_target_pairs,
            reference_view_records,
        )
        for review_stage_name, model_input_index, pose_input_index in EYE_REVIEW_STAGES
    }
    fixed_view_scores = [
        silhouette.evaluate_model_silhouette(studio_binary_model, revision_file_inputs[REFERENCE_FILE_FIELD])[0]
        for studio_binary_model in comparison_binary_models
    ]
    return {
        "fixedSilhouettes": fixed_view_scores,
        "project": studio_project_record["project"],
        "revision": studio_project_record["revision"],
        "referenceHash": studio_project_record["files"][REFERENCE_FILE_FIELD],
        "alignmentHash": hashlib.sha256(alignment_input_bytes).hexdigest(),
        "modelHashes": [
            hashlib.sha256(revision_file_bytes).hexdigest() for revision_file_bytes in model_file_inputs
        ],
        "eyeOrder": INDEPENDENT_EYE_BONES,
        "stages": review_stage_results,
    }


def run_eye_review():
    command_line_parser = argparse.ArgumentParser(description=__doc__)
    for input_path_name in INPUT_PATH_NAMES:
        command_line_parser.add_argument(input_path_name, type=Path)
    print(
        json.dumps(
            review_eye_alignment(**vars(command_line_parser.parse_args())),
            ensure_ascii=False,
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    run_eye_review()
