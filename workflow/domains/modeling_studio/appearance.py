"""가람 대기 원화와 동일한 직교 좌표에서 가시 표면의 기본색을 비교한다."""

from io import BytesIO
from copy import deepcopy
import numpy as np
import cv2
from PIL import Image
from . import silhouette as projection

PROFILE_VERSION_NAME = "garam-stand-v1"
COMPONENT_WEIGHT_TABLE = dict(silhouette=0.35, face=0.20, hair=0.15, clothing=0.15, color=0.10, proportion=0.05)
FACE_VIEW_INDICES = (0, 1, 7)
FRAME_IMAGE_SHAPE = (projection.FRAME_PIXEL_HEIGHT, projection.FRAME_PIXEL_WIDTH)
MATERIAL_PROPERTY_FIELD = "pbrMetallicRoughness"
BASE_COLOR_FIELD = "baseColorFactor"
COLOR_TEXTURE_FIELD = "baseColorTexture"
TEXTURE_COORDINATE_FIELD = "TEXCOORD_0"
VERTEX_COLOR_FIELD = "COLOR_0"
DEFAULT_MATERIAL_COLOR = [1.0, 1.0, 1.0, 1.0]
MAXIMUM_SAMPLE_BATCH = 250000
FRAME_COLUMN_GRID, FRAME_ROW_GRID = np.meshgrid(
    np.arange(FRAME_IMAGE_SHAPE[1]), np.arange(FRAME_IMAGE_SHAPE[0])
)


def load_surface_attributes(studio_binary_model, mesh_part_record, vertex_position_array):
    model_document_data = studio_binary_model.document
    material_data_record = model_document_data["materials"][mesh_part_record["material"]]
    surface_property_data = material_data_record.get(MATERIAL_PROPERTY_FIELD, {})
    vertex_attribute_data = mesh_part_record["attributes"]
    vertex_color_values = np.ones_like(vertex_position_array, dtype=float)
    if VERTEX_COLOR_FIELD in vertex_attribute_data:
        vertex_color_values *= studio_binary_model.read_accessor_values(
            vertex_attribute_data[VERTEX_COLOR_FIELD]
        )[:, :3]
    vertex_color_values *= surface_property_data.get(BASE_COLOR_FIELD, DEFAULT_MATERIAL_COLOR)[:3]
    texture_pixel_values = None
    texture_coordinate_values = np.zeros((len(vertex_position_array), 2))
    if COLOR_TEXTURE_FIELD in surface_property_data:
        texture_index_record = surface_property_data[COLOR_TEXTURE_FIELD]
        if texture_index_record.get("texCoord", 0) != 0 or texture_index_record.get("extensions"):
            raise ValueError("기본 UV 좌표를 사용하는 텍스처가 필요합니다.")
        texture_coordinate_values = studio_binary_model.read_accessor_values(
            vertex_attribute_data[TEXTURE_COORDINATE_FIELD]
        )
        texture_image_record = model_document_data["textures"][texture_index_record["index"]]
        image_buffer_index = model_document_data["images"][texture_image_record["source"]]["bufferView"]
        image_buffer_view = model_document_data["bufferViews"][image_buffer_index]
        image_start_offset = image_buffer_view.get("byteOffset", 0)
        with Image.open(
            BytesIO(
                studio_binary_model.binary[
                    image_start_offset : image_start_offset + image_buffer_view["byteLength"]
                ]
            )
        ) as texture_source_image:
            if texture_source_image.width * texture_source_image.height > 16777216:
                raise ValueError("원화 평가용 텍스처는 16메가픽셀 이하로 준비하세요.")
            texture_pixel_values = np.asarray(texture_source_image.convert("RGB"))
    return np.column_stack((vertex_color_values, texture_coordinate_values)), texture_pixel_values


def visible_triangle_samples(projected_vertex_array, triangle_index_array, *, depth_view_list=None):
    """삼각형 경계 안의 정수 표본에서 깊이가 가장 큰 표면과 무게중심 좌표를 선택한다."""
    triangle_screen_points = projected_vertex_array[triangle_index_array, :2]
    # 확대 검수에서 경계를 가로지르는 면은 표본 범위만 잘라 원래 보간 좌표를 보존한다.
    first, second, third = triangle_screen_points.transpose(1, 0, 2)
    lower = np.minimum(np.minimum(first, second), third)
    upper = np.maximum(np.maximum(first, second), third)
    pixel_box_minimum = np.maximum(0, np.ceil(lower).astype(int))
    pixel_box_maximum = np.minimum(
        np.asarray(FRAME_IMAGE_SHAPE[::-1]) - 1, np.floor(upper).astype(int)
    )
    pixel_box_extents = np.maximum(
        0, pixel_box_maximum - pixel_box_minimum + 1
    )
    triangle_sample_counts = pixel_box_extents.prod(1)
    cumulative_sample_counts = triangle_sample_counts.cumsum()
    if cumulative_sample_counts[-1] > 30000000:
        raise ValueError("겹친 삼각형이 너무 많습니다. 감량 후 다시 평가하세요.")
    depth_buffer_values = np.full(FRAME_IMAGE_SHAPE, -np.inf)
    triangle_buffer_indices = np.full(FRAME_IMAGE_SHAPE, -1)
    weight_buffer_values = np.zeros((*FRAME_IMAGE_SHAPE, 3))
    first_triangle_index = 0
    while first_triangle_index < len(triangle_index_array):
        batch_sample_limit = MAXIMUM_SAMPLE_BATCH + (
            cumulative_sample_counts[first_triangle_index - 1] if first_triangle_index else 0
        )
        last_triangle_index = max(
            first_triangle_index + 1,
            int(cumulative_sample_counts.searchsorted(batch_sample_limit, side="right")),
        )
        batch_sample_counts = triangle_sample_counts[first_triangle_index:last_triangle_index]
        sample_face_indices = np.repeat(
            np.arange(first_triangle_index, last_triangle_index), batch_sample_counts
        )
        first_triangle_index = last_triangle_index
        local_pixel_indices = np.arange(len(sample_face_indices)) - np.repeat(
            batch_sample_counts.cumsum() - batch_sample_counts, batch_sample_counts
        )
        pixel_row_offsets, pixel_column_offsets = np.divmod(
            local_pixel_indices, pixel_box_extents[sample_face_indices, 0]
        )
        sample_pixel_columns = pixel_box_minimum[sample_face_indices, 0] + pixel_column_offsets
        sample_pixel_rows = pixel_box_minimum[sample_face_indices, 1] + pixel_row_offsets
        first_corner_points, second_corner_points, third_corner_points = triangle_screen_points[
            sample_face_indices
        ].transpose(1, 2, 0)
        first_edge_x, first_edge_y = first_corner_points - third_corner_points
        second_edge_x, second_edge_y = second_corner_points - third_corner_points
        local_pixel_x, local_pixel_y = np.array([sample_pixel_columns, sample_pixel_rows]) - third_corner_points
        triangle_signed_area = first_edge_x * second_edge_y - second_edge_x * first_edge_y
        with np.errstate(divide="ignore", invalid="ignore"):
            first_corner_weight = (
                local_pixel_x * second_edge_y - local_pixel_y * second_edge_x
            ) / triangle_signed_area
            second_corner_weight = (
                first_edge_x * local_pixel_y - first_edge_y * local_pixel_x
            ) / triangle_signed_area
            sample_weight_values = np.column_stack(
                (first_corner_weight, second_corner_weight, 1 - first_corner_weight - second_corner_weight)
            )
        valid_pixel_mask = (abs(triangle_signed_area) > 1.0e-10) & (sample_weight_values >= -1.0e-8).all(1)
        valid_face_indices = sample_face_indices[valid_pixel_mask]
        valid_pixel_coordinates = sample_pixel_rows[valid_pixel_mask], sample_pixel_columns[valid_pixel_mask]
        valid_weight_values = sample_weight_values[valid_pixel_mask]
        sample_depth_values = (
            projected_vertex_array[triangle_index_array[valid_face_indices], 2] * valid_weight_values
        ).sum(1)
        np.maximum.at(depth_buffer_values, valid_pixel_coordinates, sample_depth_values)
        visible_pixel_mask = sample_depth_values == depth_buffer_values[valid_pixel_coordinates]
        visible_pixel_coordinates = tuple(
            axis_pixel_values[visible_pixel_mask] for axis_pixel_values in valid_pixel_coordinates
        )
        triangle_buffer_indices[visible_pixel_coordinates] = valid_face_indices[visible_pixel_mask]
        weight_buffer_values[visible_pixel_coordinates] = valid_weight_values[visible_pixel_mask]
    if depth_view_list is not None:
        # 카메라 쪽이 양수인 직교 투영 깊이(m). 배경은 측정값과 구분한다.
        depth_view_list.append(
            np.where(triangle_buffer_indices >= 0, depth_buffer_values, np.nan).astype(np.float32)
        )
    return triangle_buffer_indices, weight_buffer_values


def render_surface_view(
    world_vertex_positions,
    triangle_index_array,
    horizontal_projection_axis,
    vertex_attribute_values,
    texture_image_list,
    vertex_part_indices,
    *,
    depth_view_list=None,
):
    depth_projection_axis = np.cross(horizontal_projection_axis, [0, 1, 0])
    projected_vertex_array = np.column_stack(
        (
            world_vertex_positions @ horizontal_projection_axis * projection.ORTHO_PIXEL_SCALE
            + FRAME_IMAGE_SHAPE[1] / 2,
            (projection.ORTHO_HEIGHT_CENTER - world_vertex_positions[:, 1]) * projection.ORTHO_PIXEL_SCALE
            + FRAME_IMAGE_SHAPE[0] / 2,
            world_vertex_positions @ depth_projection_axis,
        )
    )
    visible_face_indices, visible_weight_values = visible_triangle_samples(
        projected_vertex_array, triangle_index_array, depth_view_list=depth_view_list
    )
    visible_pixel_mask = visible_face_indices >= 0
    visible_vertex_indices = triangle_index_array[visible_face_indices[visible_pixel_mask]]
    visible_attribute_values = np.einsum(
        "ij,ijk->ik", visible_weight_values[visible_pixel_mask], vertex_attribute_values[visible_vertex_indices]
    )
    visible_part_indices = vertex_part_indices[visible_vertex_indices[:, 0]]
    linear_color_values = visible_attribute_values[:, :3].copy()
    for mesh_part_index, texture_pixel_values in enumerate(texture_image_list):
        if texture_pixel_values is None:
            continue
        part_pixel_mask = visible_part_indices == mesh_part_index
        texture_sample_indices = np.floor(
            (visible_attribute_values[part_pixel_mask, 3:] % 1) * texture_pixel_values.shape[1::-1]
        ).astype(int)
        sampled_color_values = (
            texture_pixel_values[texture_sample_indices[:, 1], texture_sample_indices[:, 0]] / 255.0
        )
        linear_color_values[part_pixel_mask] *= np.where(
            sampled_color_values <= 0.04045,
            sampled_color_values / 12.92,
            ((sampled_color_values + 0.055) / 1.055) ** 2.4,
        )
    output_color_image = np.full((*FRAME_IMAGE_SHAPE, 3), 255, np.uint8)
    output_color_image[visible_pixel_mask] = encode_surface_colors(linear_color_values)
    output_part_indices = np.full(FRAME_IMAGE_SHAPE, -1, int)
    output_part_indices[visible_pixel_mask] = visible_part_indices
    return output_color_image, output_part_indices


def encode_surface_colors(linear_color_values):
    bounded_color_values = linear_color_values.clip(0, 1)
    return np.rint(
        255
        * np.where(
            bounded_color_values <= 0.0031308,
            bounded_color_values * 12.92,
            1.055 * bounded_color_values ** (1 / 2.4) - 0.055,
        )
    ).astype(np.uint8)


def collect_comparison_views(studio_binary_model, reference_image_bytes, *, depth_view_list=None):
    world_vertex_positions, triangle_index_array, source_mesh_parts = projection.collect_world_geometry(
        studio_binary_model
    )
    model_view_masks = projection.project_single_model(world_vertex_positions, triangle_index_array)
    reference_view_masks = projection.split_reference_views(reference_image_bytes)
    silhouette_score_data, aligned_view_masks = projection.compare_reference_views(
        model_view_masks, reference_view_masks
    )
    with Image.open(BytesIO(reference_image_bytes)) as reference_source_image:
        reference_color_cells = [
            cell_pixel_data
            for sheet_row_values in np.vsplit(np.asarray(reference_source_image.convert("RGB")), 2)
            for cell_pixel_data in np.hsplit(sheet_row_values, 4)
        ]
    surface_attribute_list, texture_image_list = zip(
        *(
            load_surface_attributes(studio_binary_model, mesh_part_record, vertex_position_array)
            for mesh_part_record, vertex_position_array, _ in source_mesh_parts
        )
    )
    vertex_attribute_values = np.vstack(surface_attribute_list)
    vertex_part_indices = np.repeat(np.arange(len(source_mesh_parts)), list(map(len, surface_attribute_list)))
    comparison_view_list = []
    for view_index_value, horizontal_projection_axis in enumerate(projection.DIRECTION_PROJECTION_AXES):
        model_pixel_mask = model_view_masks[view_index_value]
        aligned_pixel_mask = aligned_view_masks[view_index_value]
        reference_center_x, reference_center_y, reference_pixel_height = projection.calculate_mask_bounds(
            reference_view_masks[view_index_value]
        )
        model_center_x, model_center_y, model_pixel_height = projection.calculate_mask_bounds(model_pixel_mask)
        pixel_scale_factor = reference_pixel_height / model_pixel_height
        reference_color_image = cv2.remap(
            reference_color_cells[view_index_value],
            ((FRAME_COLUMN_GRID - model_center_x) * pixel_scale_factor + reference_center_x).astype(np.float32),
            ((FRAME_ROW_GRID - model_center_y) * pixel_scale_factor + reference_center_y).astype(np.float32),
            cv2.INTER_LINEAR,
        )
        reference_color_image[~aligned_pixel_mask] = 255
        model_color_image, model_part_indices = render_surface_view(
            world_vertex_positions,
            triangle_index_array,
            horizontal_projection_axis,
            vertex_attribute_values,
            texture_image_list,
            vertex_part_indices,
            depth_view_list=depth_view_list,
        )
        comparison_view_list.append(
            (reference_color_image, model_color_image, aligned_pixel_mask, model_pixel_mask, model_part_indices)
        )
    return silhouette_score_data, comparison_view_list, source_mesh_parts


def compare_local_detail(reference_color_image, model_color_image, region_pixel_mask):
    """동일 좌표의 국소 명암 구조와 RGB 차이를 함께 계산해 평탄한 면만으로 고득점하는 것을 줄인다."""
    if not region_pixel_mask.any():
        raise ValueError("평가할 원화 영역이 비었습니다.")
    detail_image_list = []
    for source_color_image in (reference_color_image, model_color_image):
        gray_pixel_values = cv2.cvtColor(source_color_image, cv2.COLOR_RGB2GRAY).astype(np.float32)
        detail_image_list.append(
            (gray_pixel_values - cv2.GaussianBlur(gray_pixel_values, (0, 0), 2))[region_pixel_mask]
        )
    first_detail_values, second_detail_values = detail_image_list
    structural_similarity_value = (2 * np.dot(first_detail_values, second_detail_values) + 1) / (
        np.dot(first_detail_values, first_detail_values)
        + np.dot(second_detail_values, second_detail_values)
        + 1
    )
    color_similarity_value = (
        1 - cv2.absdiff(reference_color_image, model_color_image)[region_pixel_mask].mean() / 255
    )
    return float(0.6 * max(0.0, structural_similarity_value) + 0.4 * color_similarity_value)


def measure_view_components(comparison_view_data, view_index_value, view_overlap_score):
    reference_color_image, model_color_image, reference_pixel_mask, model_pixel_mask, _ = comparison_view_data
    center_column_value, center_row_value, body_height_pixels = projection.calculate_mask_bounds(
        model_pixel_mask
    )
    height_fraction_values = (FRAME_ROW_GRID - center_row_value) / body_height_pixels + 0.5
    width_fraction_values = abs(FRAME_COLUMN_GRID - center_column_value) / body_height_pixels
    union_pixel_mask = reference_pixel_mask | model_pixel_mask
    shared_pixel_mask = reference_pixel_mask & model_pixel_mask
    if not shared_pixel_mask.any():
        raise ValueError("원화와 모델이 겹치지 않습니다.")
    hair_region_mask = (
        union_pixel_mask & (height_fraction_values < 0.175) & (reference_color_image[:, :, 0] < 200)
    )
    clothing_region_mask = (
        union_pixel_mask
        & (height_fraction_values >= 0.18)
        & (height_fraction_values < 0.55)
        & (width_fraction_values < 0.115)
    )
    reference_row_width = reference_pixel_mask.sum(1)
    model_row_width = model_pixel_mask.sum(1)
    width_agreement_value = (
        np.minimum(reference_row_width, model_row_width).sum()
        / np.maximum(reference_row_width, model_row_width).sum()
    )
    color_difference_values = cv2.absdiff(reference_color_image, model_color_image)[shared_pixel_mask]
    view_component_record = dict(
        silhouette=view_overlap_score,
        hair=compare_local_detail(reference_color_image, model_color_image, hair_region_mask),
        clothing=compare_local_detail(reference_color_image, model_color_image, clothing_region_mask),
        color=float(1 - color_difference_values.mean() / 255),
        proportion=float(width_agreement_value),
    )
    if view_index_value in FACE_VIEW_INDICES:
        face_region_mask = (
            union_pixel_mask
            & (height_fraction_values >= 0.08)
            & (height_fraction_values < 0.185)
            & (width_fraction_values < 0.066)
        )
        view_component_record.update(
            face=compare_local_detail(reference_color_image, model_color_image, face_region_mask)
        )
    return view_component_record


def summarize_appearance_scores(silhouette_score_data, comparison_view_list):
    view_component_list = [
        measure_view_components(
            view_data_record, view_index_value, silhouette_score_data["views"][view_index_value]
        )
        for view_index_value, view_data_record in enumerate(comparison_view_list)
    ]
    component_mean_values = {
        component_field_name: float(
            np.mean(
                [
                    view_component_record[component_field_name]
                    for view_component_record in view_component_list
                    if component_field_name in view_component_record
                ]
            )
        )
        for component_field_name in COMPONENT_WEIGHT_TABLE
    }
    total_score_value = sum(
        component_mean_values[component_field_name] * component_weight_value
        for component_field_name, component_weight_value in COMPONENT_WEIGHT_TABLE.items()
    )
    return dict(
        profile=PROFILE_VERSION_NAME,
        weights=COMPONENT_WEIGHT_TABLE,
        components=component_mean_values,
        views=view_component_list,
        total=total_score_value,
    )


def create_comparison_sheet(comparison_view_list):
    comparison_tile_list = []
    for reference_color_image, model_color_image, *_ in comparison_view_list:
        difference_color_image = cv2.absdiff(reference_color_image, model_color_image)
        comparison_tile_list.append(
            np.vstack(
                [reference_color_image, model_color_image, cv2.convertScaleAbs(difference_color_image, alpha=2)]
            )
        )
    output_image_buffer = BytesIO()
    Image.fromarray(np.hstack(comparison_tile_list)).save(output_image_buffer, format="PNG")
    return output_image_buffer.getvalue()


def refine_surface_color(studio_binary_model, source_mesh_parts, comparison_view_list, selected_part_index):
    """기존 텍스처·공유 재질을 보존하고 선택한 프리미티브에만 새 색 계수를 연결한다."""
    if type(selected_part_index) is not int or not 0 <= selected_part_index < len(source_mesh_parts):
        raise ValueError("비교 대상에서 부위 번호를 선택하세요.")
    selected_mesh_record = source_mesh_parts[selected_part_index][0]
    material_record_list = studio_binary_model.document["materials"]
    adjusted_material_record = deepcopy(material_record_list[selected_mesh_record["material"]])
    surface_property_record = adjusted_material_record.setdefault(MATERIAL_PROPERTY_FIELD, {})
    previous_color_factor = np.asarray(
        surface_property_record.get(BASE_COLOR_FIELD, DEFAULT_MATERIAL_COLOR), float
    )
    sampled_color_pairs = []
    for (
        reference_color_image,
        model_color_image,
        reference_pixel_mask,
        model_pixel_mask,
        visible_part_indices,
    ) in comparison_view_list:
        selected_pixel_mask = (
            (visible_part_indices == selected_part_index) & reference_pixel_mask & model_pixel_mask
        )
        sampled_color_pairs.append(
            np.stack((reference_color_image[selected_pixel_mask], model_color_image[selected_pixel_mask]))
        )
    reference_color_samples, model_color_samples = np.concatenate(sampled_color_pairs, axis=1).astype(float)
    if len(model_color_samples) < 50:
        raise ValueError("파악할 수 있는 부위의 표본이 부족합니다.")
    relative_color_ratio = np.median(
        (reference_color_samples + 14.025) / (model_color_samples + 14.025), axis=0
    )
    updated_color_factor = previous_color_factor.copy()
    updated_color_factor[:3] = np.minimum(
        1, previous_color_factor[:3] * np.clip(relative_color_ratio**2.4, 0.7, 1.3)
    )
    if np.allclose(previous_color_factor, updated_color_factor):
        raise ValueError("유효한 재질 보정이 없습니다. 기존 리비전을 유지합니다.")
    surface_property_record[BASE_COLOR_FIELD] = updated_color_factor.tolist()
    selected_mesh_record["material"] = len(material_record_list)
    material_record_list.append(adjusted_material_record)
    return dict(
        part=selected_part_index,
        previous=previous_color_factor.tolist(),
        updated=updated_color_factor.tolist(),
        samples=len(model_color_samples),
    )
