"""원화 한 장마다 카메라를 고정하고 본의 로컬 회전만 임시로 조정한다."""

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

from . import appearance, camera_fit, contract, face_contour, features, silhouette

FIT_POSE_FIELD = "fitPose"
POSE_REPORT_FIELD = "poseFit"
POSE_SHEET_FIELD = "poseSheet"
POSE_JOINT_NAMES = tuple(contract.HUMANOID_BONE_NAMES[index] for index in (0, 9, 12, 15))
LOCAL_ROTATION_ORDER = "YX"
# 골반, 가슴, 목, 머리 순서로 각 본의 원래 로컬 자세에 더할 수평·상하 회전(도).
BODY_SEARCH_STEPS = ((0, 0, (-6, -3, 3, 6)), (1, 0, (-8, -4, -2, 2, 4, 8)),
                     (0, 1, (-1, 1)), (1, 1, (-2, -1, 1, 2)))
HEAD_SEARCH_STEPS = ((3, 0, (-15, -10, -6, -3, 3, 6, 10, 15)),
                     (2, 0, (-4, -2, -1, 1, 2, 4)), (2, 1, (-4, -2, 2, 4)),
                     (3, 1, (-6, -3, -1, 1, 3, 6)))
FACE_SEARCH_STEPS = (
    (3, 0, (-15, -10, -8, -6, -3, -1, 1, 3, 6, 8, 10, 15)),
    (2, 0, (-4, -2, -1, 1, 2, 4)), (2, 1, (-4, -2, -1, 1, 2, 4)),
    (3, 1, (-6, -3, -2, -1, 1, 2, 3, 6)),
)
POSE_ANGLE_PENALTY = .00004


def resolve_pose_joints(studio_binary_model):
    if not all(joint_name_value in studio_binary_model.names for joint_name_value in POSE_JOINT_NAMES):
        raise ValueError("골반·가슴·목·머리 본이 있는 인간형 모델을 선택하세요.")
    pose_joint_indices = [studio_binary_model.names[joint_name_value] for joint_name_value in POSE_JOINT_NAMES]
    for parent_node_index, child_node_index in zip(pose_joint_indices, pose_joint_indices[1:]):
        while child_node_index in studio_binary_model.parents:
            child_node_index = studio_binary_model.parents[child_node_index]
            if child_node_index == parent_node_index:
                break
        else:
            raise ValueError("골반에서 머리까지 본의 연결 순서를 확인하세요.")
    return pose_joint_indices


def project_pose_vertices(studio_binary_model, pose_joint_indices, local_angle_values, camera_view_record):
    local_position_array, local_rotation_array = studio_binary_model.default_local_transforms()
    local_rotation_array[pose_joint_indices] = local_rotation_array[pose_joint_indices] @ Rotation.from_euler(
        LOCAL_ROTATION_ORDER, local_angle_values, degrees=True
    ).as_matrix()
    world_vertex_positions, _, _ = silhouette.collect_world_geometry(
        studio_binary_model, local_transforms_override=(local_position_array, local_rotation_array)
    )
    camera_parameter_values = (
        camera_view_record["yaw"] - camera_view_record["slot"] * camera_fit.NOMINAL_VIEW_STEP,
        camera_view_record["elevation"], camera_view_record["scale"] - 1,
        camera_view_record["offsetX"], camera_view_record["offsetY"]
    )
    return camera_fit.transform_camera_vertices(
        world_vertex_positions, camera_view_record["slot"], camera_parameter_values
    )


def search_local_rotations(initial_angle_values, rotation_search_steps, evaluate_pose_angles):
    """무회전을 후보에 포함하고, 같은 점수에서는 변형이 작은 자세를 유지한다."""
    best_angle_values = initial_angle_values.copy()
    best_score_value = evaluate_pose_angles(best_angle_values) - POSE_ANGLE_PENALTY * abs(best_angle_values).sum()
    for joint_table_index, rotation_axis_index, candidate_degree_values in rotation_search_steps:
        for candidate_degree_value in candidate_degree_values:
            trial_angle_values = best_angle_values.copy()
            trial_angle_values[joint_table_index, rotation_axis_index] = candidate_degree_value
            trial_score_value = evaluate_pose_angles(trial_angle_values) - POSE_ANGLE_PENALTY * abs(trial_angle_values).sum()
            if trial_score_value > best_score_value:
                best_score_value, best_angle_values = trial_score_value, trial_angle_values
    return best_angle_values


def fit_pose_view(studio_binary_model, pose_joint_indices, camera_view_record, camera_comparison_view,
                  triangle_index_array, surface_render_inputs):
    reference_color_image, _, reference_pixel_mask, camera_pixel_mask, _ = camera_comparison_view
    _, center_row_value, body_height_pixels = silhouette.calculate_mask_bounds(camera_pixel_mask)
    head_end_row = round(center_row_value - body_height_pixels * .30)
    head_pixel_region = slice(0, head_end_row)
    body_pixel_region = slice(head_end_row, None)

    def calculate_camera_vertices(local_angle_values):
        return project_pose_vertices(studio_binary_model, pose_joint_indices, local_angle_values, camera_view_record)

    def evaluate_body_angles(local_angle_values):
        model_pixel_mask = camera_fit.sample_camera_mask(calculate_camera_vertices(local_angle_values), triangle_index_array)
        if model_pixel_mask is None:
            return -np.inf
        return silhouette.calculate_mask_overlap(reference_pixel_mask[body_pixel_region], model_pixel_mask[body_pixel_region])

    body_angle_values = search_local_rotations(np.zeros((4, 2)), BODY_SEARCH_STEPS, evaluate_body_angles)
    body_camera_vertices = calculate_camera_vertices(body_angle_values)
    # 탐색 시 두상 근처의 면만 그린다. 최종 보고서는 모든 면을 다시 투영한다.
    vertex_pixel_rows = camera_fit.project_camera_pixels(body_camera_vertices)[:, 1]
    head_triangle_indices = triangle_index_array[vertex_pixel_rows[triangle_index_array].min(1) < head_end_row + 50]

    # 눈·코·입이 보이는 원화에서는 머리카락의 명암만으로 회전을 선택하지 않는다.
    face_view_enabled = camera_view_record["slot"] in appearance.FACE_VIEW_INDICES
    center_column_value = silhouette.calculate_mask_bounds(camera_pixel_mask)[0]
    relative_height_values = (appearance.FRAME_ROW_GRID[head_pixel_region] - center_row_value) / body_height_pixels + .5
    face_region_mask = ((relative_height_values >= .08) & (relative_height_values < .185)
                        & (abs(appearance.FRAME_COLUMN_GRID[head_pixel_region] - center_column_value)
                           < .066 * body_height_pixels))

    def evaluate_head_angles(local_angle_values):
        camera_vertex_positions = calculate_camera_vertices(local_angle_values)
        projected_vertex_pixels = camera_fit.project_camera_pixels(camera_vertex_positions)
        if np.any(projected_vertex_pixels < 1) or np.any(projected_vertex_pixels >= camera_fit.FRAME_CENTER_POINT * 2 - 1):
            return -np.inf
        model_color_image, model_part_indices = appearance.render_surface_view(
            camera_vertex_positions, head_triangle_indices, camera_fit.FRONT_CAMERA_AXIS, *surface_render_inputs
        )
        head_model_mask = model_part_indices[head_pixel_region] >= 0
        head_reference_mask = reference_pixel_mask[head_pixel_region]
        if not (head_reference_mask | head_model_mask).any():
            return -np.inf
        overlap_score_value = silhouette.calculate_mask_overlap(head_reference_mask, head_model_mask)
        detail_score_value = appearance.compare_local_detail(
            reference_color_image[head_pixel_region], model_color_image[head_pixel_region],
            head_reference_mask | head_model_mask
        )
        head_match_score = .65 * overlap_score_value + .35 * detail_score_value
        if not face_view_enabled:
            return head_match_score
        face_sample_mask = face_region_mask & (head_reference_mask | head_model_mask)
        if not face_sample_mask.any():
            return -np.inf
        face_detail_score = appearance.compare_local_detail(
            reference_color_image[head_pixel_region], model_color_image[head_pixel_region], face_sample_mask
        )
        return .55 * head_match_score + .45 * face_detail_score

    head_search_steps = FACE_SEARCH_STEPS if face_view_enabled else HEAD_SEARCH_STEPS
    fitted_angle_values = search_local_rotations(body_angle_values, head_search_steps, evaluate_head_angles)
    if face_view_enabled:
        # 목의 상하 회전으로 바뀐 눈높이에서 머리 수평각을 한 번 더 맞춘다.
        refined_yaw_candidates = tuple(range(-15, 16))
        fitted_angle_values = search_local_rotations(
            fitted_angle_values, ((3, 0, refined_yaw_candidates),), evaluate_head_angles
        )
    fitted_camera_vertices = calculate_camera_vertices(fitted_angle_values)
    fitted_pixel_mask = camera_fit.sample_camera_mask(fitted_camera_vertices, triangle_index_array)
    model_color_image, model_part_indices = appearance.render_surface_view(
        fitted_camera_vertices, triangle_index_array, camera_fit.FRONT_CAMERA_AXIS, *surface_render_inputs
    )
    fitted_comparison_view = (reference_color_image, model_color_image, reference_pixel_mask,
                              fitted_pixel_mask, model_part_indices)
    return fitted_angle_values, fitted_comparison_view


def measure_pose_landmarks(comparison_view_data, fixed_mask_bounds, view_index_value, face_material_index):
    reference_color_image, model_color_image, reference_pixel_mask, _, model_part_indices = comparison_view_data
    landmark_error_record = {}
    if view_index_value == face_contour.FRONT_VIEW_INDEX:
        reference_feature_data, model_feature_data = [
            features.estimate_face_features(cv2.cvtColor(source_color_image, cv2.COLOR_RGB2GRAY).astype(np.float32),
                                            fixed_mask_bounds)
            for source_color_image in (reference_color_image, model_color_image)
        ]
        for feature_field_name, reference_box_values in reference_feature_data.items():
            model_box_values = model_feature_data[feature_field_name]
            landmark_error_record[feature_field_name] = (
                float(np.linalg.norm(np.subtract(reference_box_values[:2], model_box_values[:2])))
                if reference_box_values and model_box_values else None
            )
    if face_material_index is not None and view_index_value in face_contour.REFERENCE_JAW_ANCHORS:
        face_pixel_mask = model_part_indices == face_material_index
        landmark_error_record.update(jaw=face_contour.measure_jaw_boundary(
            face_pixel_mask, fixed_mask_bounds, view_index_value
        ))
        if view_index_value in face_contour.PROFILE_FORWARD_SIGNS:
            landmark_error_record.update(profile=face_contour.measure_profile_nose(
                reference_pixel_mask, face_pixel_mask, fixed_mask_bounds,
                face_contour.PROFILE_FORWARD_SIGNS[view_index_value]
            ))
    return landmark_error_record


def evaluate_pose_alignment(studio_binary_model, fixed_comparison_views, camera_fit_report,
                            camera_comparison_views, face_material_index=None):
    pose_joint_indices = resolve_pose_joints(studio_binary_model)
    _, triangle_index_array, source_mesh_parts = silhouette.collect_world_geometry(studio_binary_model)
    attribute_value_list, texture_image_list = zip(*(
        appearance.load_surface_attributes(studio_binary_model, mesh_part_record, vertex_position_array)
        for mesh_part_record, vertex_position_array, _ in source_mesh_parts
    ))
    surface_render_inputs = (np.vstack(attribute_value_list), texture_image_list,
                             np.repeat(np.arange(len(attribute_value_list)), list(map(len, attribute_value_list))))
    fitted_comparison_views, pose_view_records, overlap_score_list = [], [], []
    for view_index_value, camera_view_record in enumerate(camera_fit_report["views"]):
        camera_comparison_view = camera_comparison_views[view_index_value]
        fixed_comparison_view = fixed_comparison_views[view_index_value]
        fitted_angle_values, fitted_comparison_view = fit_pose_view(
            studio_binary_model, pose_joint_indices, camera_view_record, camera_comparison_view,
            triangle_index_array, surface_render_inputs
        )
        fitted_comparison_views.append(fitted_comparison_view)
        overlap_score_list.append(silhouette.calculate_mask_overlap(*fitted_comparison_view[2:4]))
        fixed_mask_bounds = silhouette.calculate_mask_bounds(fixed_comparison_view[3])
        landmark_stage_records = [
            measure_pose_landmarks(stage_view_data, fixed_mask_bounds, view_index_value, face_material_index)
            for stage_view_data in (fixed_comparison_view, camera_comparison_view, fitted_comparison_view)
        ]
        pose_view_records.append(dict(slot=view_index_value, angles=fitted_angle_values.tolist(),
                                      landmarks=landmark_stage_records))
    pose_score_record = appearance.summarize_appearance_scores(dict(views=overlap_score_list), fitted_comparison_views)
    return dict(joints=POSE_JOINT_NAMES, views=pose_view_records, appearance=pose_score_record), fitted_comparison_views
