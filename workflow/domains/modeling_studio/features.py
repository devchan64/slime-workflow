"""가람 원화의 위치별 세부 지표. 얼굴은 정면 국소 대비에서 추정하고 불명확한 특징을 구분한다."""

from io import BytesIO
import cv2
import numpy as np
from PIL import Image
from .silhouette import calculate_mask_bounds

FACE_FEATURE_WINDOWS = {
    "leftEye": (-0.055, -0.007, 0.097, 0.136),
    "rightEye": (0.007, 0.055, 0.097, 0.136),
    "nose": (-0.014, 0.014, 0.127, 0.149),
    "mouth": (-0.03, 0.03, 0.145, 0.164),
}
FEATURE_MINIMUM_CONTRAST = 4.0
EDGE_MATCH_RADIUS = 2


def estimate_face_features(gray_pixel_image, model_mask_bounds):
    center_column_value, center_row_value, body_height_pixels = model_mask_bounds
    head_top_pixel = center_row_value - body_height_pixels / 2
    local_contrast_values = cv2.GaussianBlur(gray_pixel_image, (0, 0), 3) - gray_pixel_image
    face_feature_result = {}
    for feature_field_name, (
        left_edge_ratio,
        right_edge_ratio,
        top_edge_ratio,
        bottom_edge_ratio,
    ) in FACE_FEATURE_WINDOWS.items():
        first_column_index = round(center_column_value + left_edge_ratio * body_height_pixels)
        first_row_index = round(head_top_pixel + top_edge_ratio * body_height_pixels)
        contrast_patch_values = local_contrast_values[
            first_row_index : round(head_top_pixel + bottom_edge_ratio * body_height_pixels),
            first_column_index : round(center_column_value + right_edge_ratio * body_height_pixels),
        ]
        if not contrast_patch_values.size or contrast_patch_values.max() < FEATURE_MINIMUM_CONTRAST:
            face_feature_result[feature_field_name] = None
            continue
        dark_row_indices, dark_column_indices = np.nonzero(
            contrast_patch_values >= max(FEATURE_MINIMUM_CONTRAST, float(contrast_patch_values.max()) * 0.4)
        )
        face_feature_result[feature_field_name] = [
            float(first_column_index + dark_column_indices.mean()),
            float(first_row_index + dark_row_indices.mean()),
            int(np.ptp(dark_column_indices) + 1),
            int(np.ptp(dark_row_indices) + 1),
        ]
    # 턱은 양쪽 볼 아래에서 피부색 밝기 경계가 가장 좁아지는 구간을 추정한다.
    chin_start_column = round(center_column_value - 0.042 * body_height_pixels)
    chin_start_row = round(head_top_pixel + 0.162 * body_height_pixels)
    chin_patch_values = gray_pixel_image[
        chin_start_row : round(head_top_pixel + 0.19 * body_height_pixels),
        chin_start_column : round(center_column_value + 0.042 * body_height_pixels),
    ]
    face_feature_result["chin"] = None
    if chin_patch_values.shape[0] > 1 and chin_patch_values.shape[1]:
        vertical_edge_values = abs(np.diff(chin_patch_values, axis=0))
        best_patch_row = int(vertical_edge_values.mean(1).argmax())
        active_edge_columns = np.flatnonzero(vertical_edge_values[best_patch_row] > FEATURE_MINIMUM_CONTRAST)
        if len(active_edge_columns) > 2:
            face_feature_result["chin"] = [
                float(chin_start_column + active_edge_columns.mean()),
                float(chin_start_row + best_patch_row),
                int(np.ptp(active_edge_columns) + 1),
                1,
            ]
    return face_feature_result


def measure_edge_agreement(reference_edge_mask, model_edge_mask):
    total_edge_pixels = int(reference_edge_mask.sum() + model_edge_mask.sum())
    if total_edge_pixels == 0:
        return None
    match_kernel_shape = np.ones((2 * EDGE_MATCH_RADIUS + 1,) * 2, np.uint8)
    reference_neighborhood = cv2.dilate(reference_edge_mask.astype(np.uint8), match_kernel_shape)
    model_neighborhood = cv2.dilate(model_edge_mask.astype(np.uint8), match_kernel_shape)
    return float(
        ((reference_edge_mask & model_neighborhood).sum() + (model_edge_mask & reference_neighborhood).sum())
        / total_edge_pixels
    )


def extract_region_edges(source_color_image, source_pixel_mask, model_mask_bounds):
    center_column_value, center_row_value, body_height_pixels = model_mask_bounds
    row_index_values, column_index_values = np.ogrid[: source_pixel_mask.shape[0], : source_pixel_mask.shape[1]]
    height_ratio_values = (row_index_values - center_row_value) / body_height_pixels + 0.5
    gray_pixel_image = cv2.cvtColor(source_color_image, cv2.COLOR_RGB2GRAY)
    hair_region_mask = (height_ratio_values < 0.174) & source_pixel_mask & (source_color_image[:, :, 0] < 200)
    clothing_region_mask = (
        (height_ratio_values > 0.177)
        & (height_ratio_values < 0.554)
        & (abs(column_index_values - center_column_value) < 0.115 * body_height_pixels)
        & source_pixel_mask
    )
    hair_outline_mask = (
        cv2.morphologyEx(hair_region_mask.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0
    )
    strong_edge_mask = cv2.Canny(gray_pixel_image, 45, 95) > 0
    fine_edge_mask = cv2.Canny(gray_pixel_image, 10, 28) > 0
    return dict(
        hairOutline=hair_outline_mask,
        hairLayers=fine_edge_mask & hair_region_mask & ~hair_outline_mask,
        clothingEdges=strong_edge_mask & clothing_region_mask,
        folds=fine_edge_mask & ~strong_edge_mask & clothing_region_mask,
    )


def compare_feature_views(comparison_view_list):
    feature_view_records = []
    heatmap_image_tiles = []
    for view_table_index, (
        reference_color_image,
        model_color_image,
        reference_pixel_mask,
        model_pixel_mask,
        _,
    ) in enumerate(comparison_view_list):
        model_mask_bounds = calculate_mask_bounds(model_pixel_mask)
        reference_edge_masks = extract_region_edges(
            reference_color_image, reference_pixel_mask, model_mask_bounds
        )
        model_edge_masks = extract_region_edges(model_color_image, model_pixel_mask, model_mask_bounds)
        edge_score_record = {
            edge_field_name: measure_edge_agreement(edge_pixel_mask, model_edge_masks[edge_field_name])
            for edge_field_name, edge_pixel_mask in reference_edge_masks.items()
        }
        feature_view_records.append(edge_score_record)
        pixel_error_values = cv2.absdiff(reference_color_image, model_color_image).mean(2)
        heatmap_color_image = cv2.applyColorMap(
            np.clip(pixel_error_values * 3, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO
        )[:, :, ::-1].copy()
        heatmap_color_image[~(reference_pixel_mask | model_pixel_mask)] = 245
        if view_table_index == 0:
            reference_feature_data, model_feature_data = [
                estimate_face_features(
                    cv2.cvtColor(input_color_image, cv2.COLOR_RGB2GRAY).astype(np.float32), model_mask_bounds
                )
                for input_color_image in (reference_color_image, model_color_image)
            ]
            face_feature_records = {}
            for feature_field_name, reference_box_values in reference_feature_data.items():
                model_box_values = model_feature_data[feature_field_name]
                position_error_pixels = None
                if reference_box_values and model_box_values:
                    position_error_pixels = float(
                        np.linalg.norm(np.subtract(reference_box_values[:2], model_box_values[:2]))
                    )
                face_feature_records[feature_field_name] = dict(
                    reference=reference_box_values, model=model_box_values, offset=position_error_pixels
                )
        heatmap_image_tiles.append(heatmap_color_image)
    output_image_buffer = BytesIO()
    Image.fromarray(np.vstack([np.hstack(heatmap_image_tiles[:4]), np.hstack(heatmap_image_tiles[4:])])).save(
        output_image_buffer, format="PNG"
    )
    return dict(face=face_feature_records, edges=feature_view_records), output_image_buffer.getvalue()
