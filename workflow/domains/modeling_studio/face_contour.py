"""가람 대기 원화의 코·턱 위치 진단. 전신 정렬 후 얼굴만 다시 맞추지 않는다."""

import hashlib

import numpy as np

from .silhouette import FRAME_PIXEL_WIDTH, calculate_mask_bounds

GARAM_REFERENCE_DIGEST = "be32ddcf96af64318f130a852d0f63acf6e606ed532f7140a8e9065201030c8c"
GARAM_FACE_MATERIAL = "Garam · amber eyes"
GARAM_SKIN_MATERIAL = "Garam · face"
GARAM_FACE_MATERIALS = (GARAM_FACE_MATERIAL, GARAM_SKIN_MATERIAL)
FRONT_VIEW_INDEX = 0
PROFILE_FORWARD_SIGNS = {2: 1, 6: -1}
NOSE_FEATURE_KEY = "nose"
FRONT_CHEEK_ROWS = range(109, 114)
# 전신 높이 583px에서 원화의 볼 아래부터 턱끝을 지나 반대편까지 수동 표기했다.
# 좌표는 각 시점의 전신 중심 기준이며 목 위로 겹친 피부 경계도 포함한다.
REFERENCE_JAW_ANCHORS = {
    0: (207, [(25,105),(30,113),(39,119),(47,124),(51,125),(55,124),(64,118),(70,112),(75,105)]),
    1: (211, [(36,109),(43,114),(52,119),(62,123),(69,124),(73,123),(78,118),(84,110)]),
    2: (210, [(51,108),(57,113),(63,117),(71,120),(77,122),(80,122),(82,121)]),
    6: (205, [(20,120),(23,121),(27,120),(34,117),(43,112),(49,108)]),
    7: (202, [(24,110),(29,117),(35,121),(40,121),(49,118),(58,112),(66,106)]),
}
ANNOTATION_COLUMN_ORIGIN = 157
ANNOTATION_CENTER_ROW = 311
ANNOTATION_BODY_HEIGHT = 583


def measure_contour_error(reference_pixel_points, projected_pixel_points):
    """각 표본의 대응을 유지해 턱끝 이동을 최근접점으로 상쇄하지 않는다."""
    point_error_pixels = np.linalg.norm(projected_pixel_points - reference_pixel_points, axis=1)
    return dict(
        meanPx=float(point_error_pixels.mean()),
        p95Px=float(np.percentile(point_error_pixels, 95)),
        reference=reference_pixel_points.tolist(),
        model=projected_pixel_points.tolist(),
    )


def measure_jaw_boundary(face_pixel_mask, model_mask_bounds, view_index_value):
    center_column_value, center_row_value, body_height_pixels = model_mask_bounds
    annotation_center_column, anchor_point_list = REFERENCE_JAW_ANCHORS[view_index_value]
    scale_pixel_ratio = body_height_pixels / ANNOTATION_BODY_HEIGHT
    anchor_pixel_values = (
        np.array(anchor_point_list) + [ANNOTATION_COLUMN_ORIGIN - annotation_center_column,
                                       -ANNOTATION_CENTER_ROW]
    ) * scale_pixel_ratio + [center_column_value, center_row_value]
    anchor_column_values, anchor_row_values = anchor_pixel_values.T
    sample_column_values = np.arange(round(anchor_column_values[0]), round(anchor_column_values[-1])+1)
    if sample_column_values[0] < 0 or sample_column_values[-1] >= face_pixel_mask.shape[1]:
        return None
    expected_row_values = np.interp(sample_column_values, anchor_column_values, anchor_row_values)
    # 같은 열에 몸통이나 손이 있더라도 하관 주변의 얼굴 재질만 찾는다.
    local_face_pixels = face_pixel_mask[:, sample_column_values] & (
        abs(np.arange(face_pixel_mask.shape[0])[:, None] - expected_row_values) <= 15 * scale_pixel_ratio
    )
    if not local_face_pixels.any(axis=0).all():
        return None
    actual_row_values = face_pixel_mask.shape[0] - 1 - local_face_pixels[::-1].argmax(axis=0)
    expected_pixel_points = np.column_stack((sample_column_values, expected_row_values))
    actual_pixel_points = np.column_stack((sample_column_values, actual_row_values))
    jaw_error_report = measure_contour_error(expected_pixel_points, actual_pixel_points)
    jaw_error_report.update(chin=compare_contour_tips(expected_pixel_points, actual_pixel_points, 1, 1))
    return jaw_error_report


def compare_contour_tips(reference_pixel_points, projected_pixel_points, axis_index_value, forward_axis_sign):
    # 같은 높이의 픽셀이 여러 개면 해당 구간의 중심을 사용한다.
    tip_point_list = []
    for contour_pixel_points in (reference_pixel_points, projected_pixel_points):
        outward_axis_values = forward_axis_sign * contour_pixel_points[:, axis_index_value]
        tip_point_list.append(contour_pixel_points[outward_axis_values == outward_axis_values.max()].mean(0))
    expected_tip_point, actual_tip_point = tip_point_list
    return dict(reference=expected_tip_point.tolist(), model=actual_tip_point.tolist(),
                delta=(actual_tip_point - expected_tip_point).tolist(),
                offset=float(np.linalg.norm(actual_tip_point - expected_tip_point)))


def measure_profile_nose(reference_pixel_mask, face_pixel_mask, model_mask_bounds, forward_axis_sign):
    _, center_row_value, body_height_pixels = model_mask_bounds
    sample_row_values = np.arange(89, 105) - ANNOTATION_CENTER_ROW
    sample_row_values = np.rint(sample_row_values * body_height_pixels / ANNOTATION_BODY_HEIGHT
                                   + center_row_value).astype(int)
    if sample_row_values.min() < 0 or sample_row_values.max() >= face_pixel_mask.shape[0]:
        return None
    contour_point_list = []
    for source_pixel_mask in (reference_pixel_mask, face_pixel_mask):
        sample_pixel_mask = source_pixel_mask[sample_row_values]
        if not sample_pixel_mask.any(axis=1).all():
            return None
        column_pixel_values = np.arange(sample_pixel_mask.shape[1])
        outer_column_values = np.where(sample_pixel_mask, column_pixel_values * forward_axis_sign,
                                        -np.inf).max(axis=1) * forward_axis_sign
        contour_point_list.append(np.column_stack((outer_column_values, sample_row_values)))
    nose_error_report = measure_contour_error(*contour_point_list)
    nose_error_report.update(tip=compare_contour_tips(*contour_point_list, 0, forward_axis_sign))
    return nose_error_report


def measure_face_symmetry(face_pixel_mask, front_depth_map, model_mask_bounds, nose_feature_record):
    """정면의 가시 피부만 좌우 반사한다. 가려진 면이나 머리 모양은 비교하지 않는다."""
    _, center_row_value, body_height_pixels = model_mask_bounds
    # 정면 직교 카메라의 월드 X=0을 유지해 장비나 자세가 중심축을 옮기지 않게 한다.
    center_column_value = FRAME_PIXEL_WIDTH // 2
    scale_pixel_ratio = body_height_pixels / ANNOTATION_BODY_HEIGHT
    row_grid_values, column_grid_values = np.indices(face_pixel_mask.shape)
    relative_row_values = (row_grid_values - center_row_value) / scale_pixel_ratio + ANNOTATION_CENTER_ROW
    relative_column_values = (column_grid_values - center_column_value) / scale_pixel_ratio
    valid_pixel_mask = face_pixel_mask & np.isfinite(front_depth_map)
    nose_pixel_mask = valid_pixel_mask & (abs(relative_column_values) <= 13) & (
        (relative_row_values >= 91) & (relative_row_values <= 105)
    )
    if not nose_pixel_mask.any():
        return None
    peak_depth_value = front_depth_map[nose_pixel_mask].max()
    nose_tip_mask = nose_pixel_mask & (front_depth_map == peak_depth_value)
    nose_column_value = float(column_grid_values[nose_tip_mask].mean())
    cheek_center_list = []
    for sample_row_value in FRONT_CHEEK_ROWS:
        pixel_row_index = round((sample_row_value - ANNOTATION_CENTER_ROW) * scale_pixel_ratio + center_row_value)
        if not 0 <= pixel_row_index < face_pixel_mask.shape[0]:
            return None
        active_column_values = np.flatnonzero(valid_pixel_mask[pixel_row_index])
        if active_column_values.size < 2:
            return None
        cheek_center_list.append((active_column_values[0] + active_column_values[-1]) / 2)
    cheek_center_value = float(np.median(cheek_center_list))
    reflected_column_values = 2 * center_column_value - column_grid_values
    reflected_pixel_mask = (reflected_column_values >= 0) & (reflected_column_values < face_pixel_mask.shape[1])
    reflected_column_values = reflected_column_values.clip(0, face_pixel_mask.shape[1]-1)
    paired_pixel_mask = (
        valid_pixel_mask & reflected_pixel_mask & valid_pixel_mask[row_grid_values, reflected_column_values]
        & (relative_column_values < 0) & (relative_column_values >= -30)
        & (relative_row_values >= 90) & (relative_row_values <= 124)
    )
    paired_row_values, left_column_values = np.where(paired_pixel_mask)
    right_column_values = reflected_column_values[paired_pixel_mask]
    depth_difference_values = abs(front_depth_map[paired_row_values, left_column_values]
                                  - front_depth_map[paired_row_values, right_column_values])
    painted_nose_point = nose_feature_record.get("model")
    return dict(axisX=center_column_value, cheekX=cheek_center_value, noseX=nose_column_value,
                noseFromAxisPx=nose_column_value-center_column_value,
                noseFromCheeksPx=nose_column_value-cheek_center_value,
                paintedNoseX=painted_nose_point[0] if painted_nose_point else None,
                mirrorPairs=int(depth_difference_values.size),
                mirrorMeanMm=float(depth_difference_values.mean()*1000) if depth_difference_values.size else None)


def find_garam_face_index(material_names):
    """기존 통합 재질과 안구 분리 후 피부 재질 중 한 개만 명확히 식별될 때 평가한다."""
    matches = [index for index, name in enumerate(material_names) if name in GARAM_FACE_MATERIALS]
    return matches[0] if len(matches) == 1 else None


def evaluate_face_contours(comparison_view_list, front_depth_map, reference_image_bytes,
                           material_name_list, face_feature_records):
    """원화 또는 얼굴 재질이 다르면 가람 전용 기준을 적용하지 않는다."""
    face_material_index = find_garam_face_index(material_name_list)
    if hashlib.sha256(reference_image_bytes).hexdigest() != GARAM_REFERENCE_DIGEST or face_material_index is None:
        return None
    contour_view_list = []
    front_axis_record = None
    for view_index_value in REFERENCE_JAW_ANCHORS:
        _, _, reference_pixel_mask, model_pixel_mask, part_index_map = comparison_view_list[view_index_value]
        model_mask_bounds = calculate_mask_bounds(model_pixel_mask)
        face_pixel_mask = part_index_map == face_material_index
        jaw_error_record = measure_jaw_boundary(face_pixel_mask, model_mask_bounds, view_index_value)
        nose_error_record = None
        if view_index_value in PROFILE_FORWARD_SIGNS:
            nose_error_record = measure_profile_nose(reference_pixel_mask, face_pixel_mask, model_mask_bounds,
                                                    PROFILE_FORWARD_SIGNS[view_index_value])
        if view_index_value == FRONT_VIEW_INDEX:
            front_axis_record = measure_face_symmetry(face_pixel_mask, front_depth_map, model_mask_bounds,
                                                      face_feature_records[NOSE_FEATURE_KEY])
        contour_view_list.append(dict(angle=view_index_value*45, jaw=jaw_error_record, nose=nose_error_record))
    return dict(axis=front_axis_record, views=contour_view_list)
