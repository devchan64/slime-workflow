"""가람 전신 검수와 같은 414×620 직교 투영과 정수 중심·높이 정렬."""

from io import BytesIO
import numpy as np
from PIL import Image
from .contract import SILHOUETTE_TARGET_IOU, WEAPON_NODE_NAMES
from .geometry import VERTEX_POSITION_FIELD

FRAME_PIXEL_WIDTH = 414
FRAME_PIXEL_HEIGHT = 620
ORTHO_PIXEL_SCALE = FRAME_PIXEL_HEIGHT / 1.74
ORTHO_HEIGHT_CENTER = 0.82
REFERENCE_IMAGE_FORMAT = "PNG"
REFERENCE_COLOR_LIMIT = 218
OVERLAP_MASK_COLORS = np.uint8([[245, 247, 250], [241, 139, 71], [0, 189, 170], [38, 52, 73]])
DIRECTION_PROJECTION_AXES = np.array(
    [
        [np.cos(projection_view_index * np.pi / 4), 0, np.sin(projection_view_index * np.pi / 4)]
        for projection_view_index in range(8)
    ]
)


def calculate_mask_bounds(binary_pixel_mask):
    occupied_pixel_rows, occupied_pixel_columns = np.nonzero(binary_pixel_mask)
    if not len(occupied_pixel_rows):
        raise ValueError("빈 방향을 비교할 수 없습니다.")
    return (
        (int(occupied_pixel_columns.min() + occupied_pixel_columns.max()) + 1) // 2,
        (int(occupied_pixel_rows.min() + occupied_pixel_rows.max()) + 1) // 2,
        int(np.ptp(occupied_pixel_rows)) + 1,
    )


def split_reference_views(reference_image_bytes):
    try:
        return decode_reference_views(reference_image_bytes)
    except (OSError, Image.DecompressionBombError) as reference_image_error:
        raise ValueError("4열 2행의 유효한 PNG 파일이 필요합니다.") from reference_image_error


def decode_reference_views(reference_image_bytes):
    with Image.open(BytesIO(reference_image_bytes), formats=[REFERENCE_IMAGE_FORMAT]) as reference_sheet_image:
        if (
            reference_sheet_image.width * reference_sheet_image.height > 24000000
            or reference_sheet_image.width % 4
            or reference_sheet_image.height % 2
        ):
            raise ValueError("4열 2행 원화를 선택하세요.")
        rgba_pixel_array = np.asarray(reference_sheet_image.convert("RGBA"))
        reference_pixel_mask = (rgba_pixel_array[:, :, :3].min(2) < REFERENCE_COLOR_LIMIT) & (
            rgba_pixel_array[:, :, 3] > 127
        )
    return [
        view_cell_mask
        for view_row_mask in np.vsplit(reference_pixel_mask, 2)
        for view_cell_mask in np.hsplit(view_row_mask, 4)
    ]


def align_reference_mask(reference_pixel_mask, model_mask_bounds):
    reference_center_x, reference_center_y, reference_pixel_height = calculate_mask_bounds(reference_pixel_mask)
    model_center_x, model_center_y, model_pixel_height = model_mask_bounds
    reference_scale_factor = reference_pixel_height / model_pixel_height
    source_column_indices = (
        np.floor((np.arange(FRAME_PIXEL_WIDTH) - model_center_x) * reference_scale_factor + 0.5).astype(int)
        + reference_center_x
    )
    source_row_indices = (
        np.floor((np.arange(FRAME_PIXEL_HEIGHT) - model_center_y) * reference_scale_factor + 0.5).astype(int)
        + reference_center_y
    )
    reference_image_height, reference_image_width = reference_pixel_mask.shape
    return (
        reference_pixel_mask[
            source_row_indices.clip(0, reference_image_height - 1)[:, None],
            source_column_indices.clip(0, reference_image_width - 1),
        ]
        & ((source_row_indices >= 0) & (source_row_indices < reference_image_height))[:, None]
        & ((source_column_indices >= 0) & (source_column_indices < reference_image_width))
    )


def calculate_mask_overlap(first_pixel_mask, second_pixel_mask):
    return float(
        np.count_nonzero(first_pixel_mask & second_pixel_mask)
        / np.count_nonzero(first_pixel_mask | second_pixel_mask)
    )


def rasterize_triangle_rows(projected_triangle_array):
    # 수평 스캔선 양끝을 구하면 깊이 정렬 없이 닫힌 삼각형의 합집합을 정확히 구할 수 있다.
    row_offset_counts = np.zeros((FRAME_PIXEL_HEIGHT, FRAME_PIXEL_WIDTH + 1), np.int32)
    for batch_start_index in range(0, len(projected_triangle_array), 1500):
        triangle_batch_values = projected_triangle_array[batch_start_index : batch_start_index + 1500]
        triangle_x_values, triangle_y_values = triangle_batch_values.transpose(2, 0, 1)
        scan_row_start = np.ceil(triangle_y_values.min(1)).astype(int)
        scan_row_count = np.maximum(0, np.floor(triangle_y_values.max(1)).astype(int) - scan_row_start + 1)
        triangle_row_indices = np.repeat(np.arange(len(scan_row_count)), scan_row_count)
        scan_row_indices = np.repeat(
            scan_row_start - np.cumsum(scan_row_count) + scan_row_count, scan_row_count
        ) + np.arange(len(triangle_row_indices))
        edge_x_start = triangle_x_values[triangle_row_indices]
        edge_y_start = triangle_y_values[triangle_row_indices]
        edge_y_end = np.roll(edge_y_start, 1, axis=1)
        edge_y_delta = edge_y_end - edge_y_start
        edge_row_factor = np.divide(
            scan_row_indices[:, None] - edge_y_start,
            edge_y_delta,
            out=np.full_like(edge_y_start, -1.0),
            where=edge_y_delta != 0,
        )
        edge_row_valid = (edge_row_factor >= 0) & (edge_row_factor <= 1)
        edge_x_intersection = edge_x_start + edge_row_factor * (np.roll(edge_x_start, 1, axis=1) - edge_x_start)
        left_pixel_index = np.ceil(
            np.where(edge_row_valid, edge_x_intersection, FRAME_PIXEL_WIDTH).min(1)
        ).astype(int)
        right_pixel_index = np.floor(np.where(edge_row_valid, edge_x_intersection, -1).max(1)).astype(int)
        valid_pixel_range = left_pixel_index <= right_pixel_index
        np.add.at(
            row_offset_counts, (scan_row_indices[valid_pixel_range], left_pixel_index[valid_pixel_range]), 1
        )
        np.add.at(
            row_offset_counts,
            (scan_row_indices[valid_pixel_range], right_pixel_index[valid_pixel_range] + 1),
            -1,
        )
    return row_offset_counts[:, :-1].cumsum(1) > 0


def collect_world_geometry(studio_binary_model, *, local_transforms_override=None):
    node_world_transforms = studio_binary_model.calculate_world_transforms(*(local_transforms_override or ()))
    combined_world_positions, combined_triangle_indices, source_mesh_parts = [], [], []
    # 장비를 연결한 리비전에서도 대기 원화와 같은 신체만 투영한다.
    weapon_root_index = studio_binary_model.names.get(WEAPON_NODE_NAMES[0])
    equipment_node_indices = set()
    for current_node_index in studio_binary_model.order:
        if (
            current_node_index == weapon_root_index
            or studio_binary_model.parents.get(current_node_index) in equipment_node_indices
        ):
            equipment_node_indices.add(current_node_index)
    vertex_index_offset = 0
    for (
        mesh_node_index,
        mesh_part_record,
        vertex_position_array,
        triangle_index_array,
    ) in studio_binary_model.collect_mesh_parts():
        if mesh_node_index in equipment_node_indices:
            continue
        vertex_world_transforms = studio_binary_model.calculate_vertex_matrices(
            mesh_node_index, mesh_part_record, node_world_transforms
        )
        world_vertex_positions = (vertex_world_transforms[:, :3, :3] @ vertex_position_array[..., None])[
            ..., 0
        ] + vertex_world_transforms[:, :3, 3]
        combined_world_positions.append(world_vertex_positions)
        combined_triangle_indices.append(triangle_index_array.astype(int) + vertex_index_offset)
        source_mesh_parts.append((mesh_part_record, vertex_position_array, vertex_world_transforms))
        vertex_index_offset += len(vertex_position_array)
    return (
        np.concatenate(combined_world_positions),
        np.concatenate(combined_triangle_indices),
        source_mesh_parts,
    )


def project_single_model(world_vertex_positions, combined_triangle_indices):
    vertical_pixel_values = (
        ORTHO_HEIGHT_CENTER - world_vertex_positions[:, 1]
    ) * ORTHO_PIXEL_SCALE + FRAME_PIXEL_HEIGHT / 2
    all_view_masks = []
    for horizontal_projection_axis in DIRECTION_PROJECTION_AXES:
        horizontal_pixel_values = (
            world_vertex_positions @ horizontal_projection_axis * ORTHO_PIXEL_SCALE + FRAME_PIXEL_WIDTH / 2
        )
        if (
            horizontal_pixel_values.min() < 1
            or horizontal_pixel_values.max() >= FRAME_PIXEL_WIDTH - 1
            or vertical_pixel_values.min() < 1
            or vertical_pixel_values.max() >= FRAME_PIXEL_HEIGHT - 1
        ):
            raise ValueError(
                "고정 직교 카메라 밖의 정점이 있습니다. 장비를 제외한 대기 모델과 m 단위를 확인하세요."
            )
        projected_vertex_positions = np.column_stack((horizontal_pixel_values, vertical_pixel_values))
        all_view_masks.append(rasterize_triangle_rows(projected_vertex_positions[combined_triangle_indices]))
    return all_view_masks


def compare_reference_views(all_view_masks, reference_view_masks):
    aligned_reference_views = [
        align_reference_mask(reference_view_mask, calculate_mask_bounds(projected_model_mask))
        for reference_view_mask, projected_model_mask in zip(reference_view_masks, all_view_masks, strict=True)
    ]
    individual_overlap_values = [
        calculate_mask_overlap(reference_view_mask, projected_model_mask)
        for reference_view_mask, projected_model_mask in zip(aligned_reference_views, all_view_masks)
    ]
    mean_overlap_value = float(np.mean(individual_overlap_values))
    # Jaccard 거리 삼각부등식. 반대쪽 출력이 정확히 거울상일 때 현재 정렬에 대한 쌍별 상한을 계산한다.
    reflected_pair_limits = []
    for front_view_index in range(4):
        front_reference_mask = aligned_reference_views[front_view_index]
        back_reference_mask = np.roll(aligned_reference_views[front_view_index + 4][:, ::-1], 1, axis=1)
        reflected_back_model = np.roll(all_view_masks[front_view_index + 4][:, ::-1], 1, axis=1)
        symmetry_error_value = 1 - calculate_mask_overlap(
            all_view_masks[front_view_index], reflected_back_model
        )
        reflected_pair_limits.append(
            min(
                1,
                (1 + calculate_mask_overlap(front_reference_mask, back_reference_mask) + symmetry_error_value)
                / 2,
            )
        )
    return dict(
        views=individual_overlap_values,
        mean=mean_overlap_value,
        target=SILHOUETTE_TARGET_IOU,
        passed=mean_overlap_value >= SILHOUETTE_TARGET_IOU,
        alignedBound=float(np.mean(reflected_pair_limits)),
    ), aligned_reference_views


def evaluate_model_silhouette(studio_binary_model, reference_image_bytes):
    reference_view_masks = split_reference_views(reference_image_bytes)
    world_vertex_positions, combined_triangle_indices, _ = collect_world_geometry(studio_binary_model)
    all_view_masks = project_single_model(world_vertex_positions, combined_triangle_indices)
    comparison_result_data, aligned_reference_views = compare_reference_views(
        all_view_masks, reference_view_masks
    )
    comparison_tile_colors = [
        OVERLAP_MASK_COLORS[reference_view_mask.astype(int) + 2 * projected_model_mask]
        for reference_view_mask, projected_model_mask in zip(aligned_reference_views, all_view_masks)
    ]
    comparison_image_buffer = BytesIO()
    Image.fromarray(
        np.vstack([np.hstack(comparison_tile_colors[:4]), np.hstack(comparison_tile_colors[4:])])
    ).save(comparison_image_buffer, format="PNG")
    return comparison_result_data, comparison_image_buffer.getvalue()


def calculate_contour_displacement(world_vertex_positions, all_view_masks, aligned_reference_views):
    """여덟 투영의 수평 경계 오차를 한 월드 변위장에 모은다. 반대 시점도 같은 정점을 움직인다."""
    from scipy.ndimage import gaussian_filter, map_coordinates

    displacement_vector_sum = np.zeros_like(world_vertex_positions)
    row_pixel_coordinates = (
        ORTHO_HEIGHT_CENTER - world_vertex_positions[:, 1]
    ) * ORTHO_PIXEL_SCALE + FRAME_PIXEL_HEIGHT / 2
    for horizontal_projection_axis, actual_pixel_mask, aligned_reference_mask in zip(
        DIRECTION_PROJECTION_AXES, all_view_masks, aligned_reference_views
    ):
        projected_pixel_columns = (
            world_vertex_positions @ horizontal_projection_axis * ORTHO_PIXEL_SCALE + FRAME_PIXEL_WIDTH / 2
        )
        pixel_difference_values = aligned_reference_mask.astype(float) - actual_pixel_mask
        blurred_mask_delta = gaussian_filter(pixel_difference_values, 0.55)
        edge_gradient_values = gaussian_filter(actual_pixel_mask.astype(float), 0.55, order=(0, 1))
        horizontal_shift_values = map_coordinates(
            -blurred_mask_delta * edge_gradient_values,
            [row_pixel_coordinates, projected_pixel_columns],
            order=1,
        )
        displacement_vector_sum += horizontal_shift_values[:, None] * horizontal_projection_axis
    # 3D 공간에서 인접한 표면 정점의 이동을 함께 완화해 부위 경계 틈새를 줄인다.
    grid_vertex_indices = np.rint((world_vertex_positions - world_vertex_positions.min(0)) / 0.005).astype(int)
    grid_shape_values = tuple(grid_vertex_indices.max(0) + 1)
    grid_query_indices = tuple(grid_vertex_indices.T)
    node_weight_values = np.zeros(grid_shape_values)
    np.add.at(node_weight_values, grid_query_indices, 1.0)
    smoothed_grid_weights = gaussian_filter(node_weight_values, 1.2)
    for coordinate_axis_index in (0, 2):
        grid_offset_values = np.zeros(grid_shape_values)
        np.add.at(grid_offset_values, grid_query_indices, displacement_vector_sum[:, coordinate_axis_index])
        combined_offset_field = gaussian_filter(grid_offset_values, 1.2) / np.maximum(
            1.0e-8, smoothed_grid_weights
        )
        displacement_vector_sum[:, coordinate_axis_index] = map_coordinates(
            combined_offset_field,
            ((world_vertex_positions - world_vertex_positions.min(0)) / 0.005).T,
            order=1,
            mode="nearest",
        )
    # 끝점이 한 픽셀만 바뀌어도 원화 정렬이 흔들리므로 외곽 극점은 고정한다.
    for horizontal_projection_axis in DIRECTION_PROJECTION_AXES[:4]:
        horizontal_projection_values = world_vertex_positions @ horizontal_projection_axis
        outer_vertex_flags = (
            np.minimum(
                horizontal_projection_values - horizontal_projection_values.min(),
                horizontal_projection_values.max() - horizontal_projection_values,
            )
            < 0.012
        )
        displacement_vector_sum[outer_vertex_flags] = 0
    return np.clip(displacement_vector_sum * 6, -1, 1) / ORTHO_PIXEL_SCALE


def optimize_single_silhouette(studio_binary_model, reference_image_bytes):
    """현재 후보를 포함해 같은 직교 카메라로 계산한 최고 평균만 남긴다. 실제 GLB 점수는 저장 직전에 재검사한다."""
    from .geometry import GLB_VECTOR_FORMAT, VERTEX_NORMAL_FIELD
    from .modeling import calculate_vertex_normals

    reference_view_masks = split_reference_views(reference_image_bytes)
    world_vertex_positions, triangle_index_array, source_mesh_parts = collect_world_geometry(
        studio_binary_model
    )
    all_view_masks = project_single_model(world_vertex_positions, triangle_index_array)
    best_result_record, aligned_reference_views = compare_reference_views(all_view_masks, reference_view_masks)
    original_mean_score = best_result_record["mean"]
    if any(mesh_part_data.get("targets") for mesh_part_data, _, _ in source_mesh_parts):
        raise ValueError("모프가 있는 메시는 자동 윤곽 보정을 지원하지 않습니다.")
    best_vertex_positions = world_vertex_positions
    for adjustment_scale_value in (0.35, 0.18):
        vertex_displacement_field = calculate_contour_displacement(
            best_vertex_positions, all_view_masks, aligned_reference_views
        )
        trial_vertex_positions = best_vertex_positions + adjustment_scale_value * vertex_displacement_field
        trial_view_masks = project_single_model(trial_vertex_positions, triangle_index_array)
        trial_result_record, trial_reference_views = compare_reference_views(
            trial_view_masks, reference_view_masks
        )
        if trial_result_record["mean"] > best_result_record["mean"]:
            best_result_record, aligned_reference_views = trial_result_record, trial_reference_views
            best_vertex_positions, all_view_masks = trial_vertex_positions, trial_view_masks
    if best_result_record["mean"] <= original_mean_score:
        raise ValueError("평균이 개선되는 변위가 없습니다. 현재 리비전을 유지했습니다.")
    vertex_start_offset = 0
    for mesh_part_record, vertex_position_array, vertex_world_transforms in source_mesh_parts:
        vertex_end_offset = vertex_start_offset + len(vertex_position_array)
        vertex_delta_values = (best_vertex_positions - world_vertex_positions)[
            vertex_start_offset:vertex_end_offset
        ]
        local_delta_values = (
            np.linalg.inv(vertex_world_transforms[:, :3, :3]) @ vertex_delta_values[..., None]
        )[..., 0]
        adjusted_vertex_positions = vertex_position_array + local_delta_values
        triangle_vertex_indices = studio_binary_model.read_accessor_values(mesh_part_record["indices"]).reshape(
            -1, 3
        )
        adjusted_normal_vectors = calculate_vertex_normals(adjusted_vertex_positions, triangle_vertex_indices)
        mesh_part_record["attributes"][VERTEX_POSITION_FIELD] = studio_binary_model.append_accessor_values(
            adjusted_vertex_positions, GLB_VECTOR_FORMAT, include_value_bounds=True
        )
        mesh_part_record["attributes"][VERTEX_NORMAL_FIELD] = studio_binary_model.append_accessor_values(
            adjusted_normal_vectors, GLB_VECTOR_FORMAT
        )
        vertex_start_offset = vertex_end_offset
    return original_mean_score
