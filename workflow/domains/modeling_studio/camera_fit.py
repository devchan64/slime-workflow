"""고정 원화 좌표에서만 카메라를 맞춘다. 메시와 기존 판정은 변경하지 않는다."""

import cv2
import numpy as np
from scipy.spatial import cKDTree

from . import appearance, face_contour, silhouette

FIT_CAMERA_FIELD = "fitCamera"
CAMERA_SHEET_FIELD = "cameraSheet"
CAMERA_REPORT_FIELD = "cameraFit"
START_YAW_OFFSETS = (0., -12., 12.)
CAMERA_PARAMETER_LIMITS = np.array([22.5, 30., .15, 45., 45.])
MAXIMUM_FIT_ITERATIONS = 12
NOMINAL_VIEW_STEP = 45
FRONT_CAMERA_AXIS = np.array([1., 0., 0.])
FRAME_CENTER_POINT = np.array([silhouette.FRAME_PIXEL_WIDTH, silhouette.FRAME_PIXEL_HEIGHT]) / 2
CAMERA_PIVOT_POINT = np.array([0., silhouette.ORTHO_HEIGHT_CENTER, 0.])
BOUNDARY_FILTER_KERNEL = np.ones((3, 3), np.uint8)


def transform_camera_vertices(world_vertex_positions, view_index_value, camera_parameter_values):
    """수평각은 정면에서 우측으로 돌고, 양의 고도는 위에서 내려다본다. 이동은 화면 px이다."""
    yaw_offset_degrees, elevation_angle_degrees, scale_ratio_delta, offset_pixel_x, offset_pixel_y = camera_parameter_values
    yaw_angle_radians = np.deg2rad(view_index_value * NOMINAL_VIEW_STEP + yaw_offset_degrees)
    pitch_angle_radians = np.deg2rad(elevation_angle_degrees)
    horizontal_axis_values = np.array([np.cos(yaw_angle_radians), 0., np.sin(yaw_angle_radians)])
    ground_depth_axis = np.cross(horizontal_axis_values, [0., 1., 0.])
    view_depth_axis = ground_depth_axis * np.cos(pitch_angle_radians) + [0., np.sin(pitch_angle_radians), 0.]
    view_rotation_matrix = np.column_stack(
        (horizontal_axis_values, np.cross(view_depth_axis, horizontal_axis_values), view_depth_axis)
    )
    pixel_translation_metres = np.array([offset_pixel_x, -offset_pixel_y, 0.]) / silhouette.ORTHO_PIXEL_SCALE
    return ((world_vertex_positions - CAMERA_PIVOT_POINT) @ view_rotation_matrix
            * (1 + scale_ratio_delta) + CAMERA_PIVOT_POINT + pixel_translation_metres)


def project_camera_pixels(camera_vertex_positions):
    return ((camera_vertex_positions[:, :2] - CAMERA_PIVOT_POINT[:2])
            * [silhouette.ORTHO_PIXEL_SCALE, -silhouette.ORTHO_PIXEL_SCALE] + FRAME_CENTER_POINT)


def sample_camera_mask(camera_vertex_positions, triangle_index_array):
    projected_vertex_pixels = project_camera_pixels(camera_vertex_positions)
    if np.any(projected_vertex_pixels < 1) or np.any(projected_vertex_pixels >= FRAME_CENTER_POINT * 2 - 1):
        return None
    return silhouette.rasterize_triangle_rows(projected_vertex_pixels[triangle_index_array])


def estimate_camera_step(world_vertex_positions, view_index_value, current_camera_values,
                         current_pixel_mask, signed_distance_map, distance_gradient_map):
    """경계에서 원화까지의 법선 거리와 카메라 수치 미분으로 다음 이동량을 추정한다."""
    inner_pixel_mask = cv2.erode(current_pixel_mask.astype(np.uint8), BOUNDARY_FILTER_KERNEL)
    edge_pixel_rows, edge_pixel_columns = np.where(current_pixel_mask & (inner_pixel_mask == 0))
    edge_pixel_positions = np.column_stack((edge_pixel_columns, edge_pixel_rows))
    current_vertex_pixels = project_camera_pixels(
        transform_camera_vertices(world_vertex_positions, view_index_value, current_camera_values)
    )
    _, nearest_vertex_indices = cKDTree(current_vertex_pixels).query(edge_pixel_positions)
    edge_vertex_positions = world_vertex_positions[nearest_vertex_indices]
    normal_vector_values = distance_gradient_map[edge_pixel_rows, edge_pixel_columns]
    residual_pixel_values = signed_distance_map[edge_pixel_rows, edge_pixel_columns]
    derivative_column_list = []
    for parameter_step_values in np.eye(5) * .0001:
        shifted_vertex_pixels = project_camera_pixels(transform_camera_vertices(
            edge_vertex_positions, view_index_value, current_camera_values + parameter_step_values
        ))
        pixel_delta_values = shifted_vertex_pixels - current_vertex_pixels[nearest_vertex_indices]
        derivative_column_list.append((pixel_delta_values * normal_vector_values).sum(1) / .0001)
    jacobian_matrix_values = np.column_stack(derivative_column_list)
    robust_weight_values = (1 + (residual_pixel_values / 4) ** 2) ** -.25
    return np.linalg.lstsq(jacobian_matrix_values * robust_weight_values[:, None],
                           -residual_pixel_values * robust_weight_values, rcond=1e-6)[0]


def refine_camera_view(world_vertex_positions, triangle_index_array, view_index_value,
                    reference_pixel_mask, baseline_pixel_mask, initial_yaw_offset):
    """경계 기반 후보 중 원화와 실제 삼각형 IoU가 가장 높은 결과를 보존한다."""
    signed_distance_map = (
        cv2.distanceTransform((~reference_pixel_mask).astype(np.uint8), cv2.DIST_L2, 5)
        - cv2.distanceTransform(reference_pixel_mask.astype(np.uint8), cv2.DIST_L2, 5)
    )
    signed_distance_map = cv2.GaussianBlur(signed_distance_map, (0, 0), 1.0) + .5
    distance_gradient_map = np.stack(np.gradient(signed_distance_map)[::-1], axis=2)
    current_camera_values = np.zeros(5)
    current_pixel_mask = baseline_pixel_mask
    best_camera_values = current_camera_values
    best_pixel_mask = baseline_pixel_mask
    best_overlap_value = silhouette.calculate_mask_overlap(reference_pixel_mask, baseline_pixel_mask)
    if best_overlap_value == 1:
        return best_camera_values, best_pixel_mask, best_overlap_value
    if initial_yaw_offset:
        current_camera_values = np.array([initial_yaw_offset, 0., 0., 0., 0.])
        current_pixel_mask = sample_camera_mask(
            transform_camera_vertices(world_vertex_positions, view_index_value, current_camera_values),
            triangle_index_array
        )
        if current_pixel_mask is None or not current_pixel_mask.any():
            return best_camera_values, best_pixel_mask, best_overlap_value
        initial_overlap_score = silhouette.calculate_mask_overlap(reference_pixel_mask, current_pixel_mask)
        if initial_overlap_score > best_overlap_value:
            best_camera_values, best_pixel_mask, best_overlap_value = current_camera_values, current_pixel_mask, initial_overlap_score
    for iteration_index_value in range(MAXIMUM_FIT_ITERATIONS):
        camera_step_values = estimate_camera_step(
            world_vertex_positions, view_index_value, current_camera_values, current_pixel_mask,
            signed_distance_map, distance_gradient_map
        )
        next_camera_values = np.clip(current_camera_values + camera_step_values,
                                     -CAMERA_PARAMETER_LIMITS, CAMERA_PARAMETER_LIMITS)
        if np.max(abs(next_camera_values - current_camera_values) / CAMERA_PARAMETER_LIMITS) < .0003:
            break
        next_pixel_mask = sample_camera_mask(
            transform_camera_vertices(world_vertex_positions, view_index_value, next_camera_values),
            triangle_index_array
        )
        if next_pixel_mask is None or not next_pixel_mask.any():
            break
        current_camera_values, current_pixel_mask = next_camera_values, next_pixel_mask
        current_overlap_value = silhouette.calculate_mask_overlap(reference_pixel_mask, current_pixel_mask)
        if current_overlap_value > best_overlap_value:
            best_camera_values, best_pixel_mask = current_camera_values, current_pixel_mask
            best_overlap_value = current_overlap_value
    return best_camera_values, best_pixel_mask, best_overlap_value


def evaluate_camera_alignment(studio_binary_model, fixed_comparison_views, face_material_index=None):
    world_vertex_positions, triangle_index_array, source_mesh_parts = silhouette.collect_world_geometry(studio_binary_model)
    attribute_value_list, texture_image_list = zip(*(
        appearance.load_surface_attributes(studio_binary_model, mesh_part_record, vertex_position_array)
        for mesh_part_record, vertex_position_array, _ in source_mesh_parts
    ))
    vertex_attribute_values = np.vstack(attribute_value_list)
    vertex_part_indices = np.repeat(np.arange(len(attribute_value_list)), list(map(len, attribute_value_list)))
    fitted_comparison_views, camera_view_records, overlap_score_list = [], [], []
    for view_index_value, fixed_view_data in enumerate(fixed_comparison_views):
        reference_color_image, model_color_image, reference_pixel_mask, baseline_pixel_mask, model_part_indices = fixed_view_data
        camera_parameter_values, fitted_pixel_mask, overlap_score_value = fit_camera_view(
            world_vertex_positions, triangle_index_array, view_index_value, reference_pixel_mask, baseline_pixel_mask
        )
        if camera_parameter_values.any():
            model_color_image, model_part_indices = appearance.render_surface_view(
                transform_camera_vertices(world_vertex_positions, view_index_value, camera_parameter_values),
                triangle_index_array, FRONT_CAMERA_AXIS, vertex_attribute_values, texture_image_list, vertex_part_indices
            )
        fitted_comparison_views.append((reference_color_image, model_color_image, reference_pixel_mask,
                                        fitted_pixel_mask, model_part_indices))
        yaw_offset_degrees, elevation_angle_degrees, scale_ratio_delta, offset_pixel_x, offset_pixel_y = camera_parameter_values.tolist()
        camera_view_records.append(dict(
            slot=view_index_value, yaw=(view_index_value * NOMINAL_VIEW_STEP + yaw_offset_degrees) % 360,
            elevation=elevation_angle_degrees, scale=1 + scale_ratio_delta, offsetX=offset_pixel_x,
            offsetY=offset_pixel_y, fixedIoU=silhouette.calculate_mask_overlap(reference_pixel_mask, baseline_pixel_mask),
            fittedIoU=overlap_score_value
        ))
        if face_material_index is not None and view_index_value in face_contour.REFERENCE_JAW_ANCHORS:
            # 원화 주석은 고정 시점에서 정렬한 좌표에 남긴다.
            jaw_error_record = face_contour.measure_jaw_boundary(
                model_part_indices == face_material_index, silhouette.calculate_mask_bounds(baseline_pixel_mask), view_index_value
            )
            camera_view_records[-1].update(jaw=jaw_error_record)
        overlap_score_list.append(overlap_score_value)
    fitted_score_record = appearance.summarize_appearance_scores(dict(views=overlap_score_list), fitted_comparison_views)
    return dict(views=camera_view_records, appearance=fitted_score_record), fitted_comparison_views


def fit_camera_view(world_vertex_positions, triangle_index_array, view_index_value,
                    reference_pixel_mask, baseline_pixel_mask):
    if not reference_pixel_mask.any() or not baseline_pixel_mask.any():
        raise ValueError("빈 윤곽은 카메라 정합에 사용할 수 없습니다.")
    camera_search_results = (
        refine_camera_view(world_vertex_positions, triangle_index_array, view_index_value,
                           reference_pixel_mask, baseline_pixel_mask, initial_yaw_offset)
        for initial_yaw_offset in START_YAW_OFFSETS
    )
    return max(camera_search_results, key=lambda camera_fit_result: camera_fit_result[2])
