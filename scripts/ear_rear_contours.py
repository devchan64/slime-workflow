"""r27.1 후면 원화의 등고선 층을 양측 귀 조형과 독립 비교에 쓴다."""

import numpy as np
from scipy.ndimage import binary_erosion, gaussian_filter, map_coordinates

from scripts.ear_root_sections import OFFSET, pixels
from workflow.domains.modeling_studio import depth_contours as dc
from workflow.domains.modeling_studio import head_sheet

REAR = 4
STEP_MM = 2
PROFILE_Y = (799, 805, 815, 825, 830, 839)
PROFILE_BACK = (39, 43, 46, 47.5, 47, 43)


def render(points, faces, views):
    depth, mask, *_ = dc.rasterize(points, faces, REAR, views[REAR])
    return np.where(mask, depth, np.nan)[OFFSET : OFFSET + head_sheet.SIZE]


def calibrate(base, mask, relative):
    """고정된 중앙 두상에서만 상대 깊이 척도를 맞추고 양쪽 귀를 분리한다."""
    y, x = np.indices(base.shape)
    valid = binary_erosion(
        np.isfinite(base) & mask & np.isfinite(relative), iterations=3
    )
    scale, bias = dc.fit_relative_depth(relative, base, valid & (x > 125) & (x < 288))
    roi = (
        valid
        & (y >= 160)
        & (y <= 262)
        & (((x >= 48) & (x < 104)) | ((x >= 310) & (x < 366)))
    )
    return relative * scale + bias, roi


def smooth(value):
    t = np.clip(value, 0, 1)
    return t * t * (3 - 2 * t)


def adjust(points, ids, views, target, shift_mm, gain):
    """대칭 투영한 두 귀의 등고선 층 차이를 평균하고, 측면 후연 정점 근처의 전후 이동은 억제한다."""
    xyz = points[ids] * 1000
    x, y, z = xyz.T
    width = abs(x)
    back = -z
    field = gaussian_filter(target, 1.5)
    errors = []
    for sign in (-1, 1):
        xy = pixels(np.column_stack([sign * width, y, z]), REAR, views[REAR])
        ref = map_coordinates(field, xy[:, 1::-1].T, order=1)
        errors.append(
            STEP_MM * (np.floor(ref / STEP_MM) - np.floor(xy[:, 2] / STEP_MM))
        )
    residual = np.mean(errors, axis=0)
    weight = (
        smooth((width - 74.5) / 6)
        * smooth((back - 26) / 12)
        * smooth((y - 790) / 14)
        * smooth((848 - y) / 14)
    )
    peak = np.interp(y, PROFILE_Y, PROFILE_BACK)
    result = points.copy()
    result[ids, 0] += np.sign(x) * weight * shift_mm * 0.001
    result[ids, 2] -= (
        np.clip(residual, -12, 12)
        * weight
        * gain
        * 0.001
        * smooth((peak - back - 1.5) / 4)
    )
    return result.astype(np.float32).astype(float)


def compare(target, roi, before, after):
    common = roi & np.isfinite(before) & np.isfinite(after)
    if not common.any():
        raise ValueError("후면 공통 표본이 없습니다.")

    def score(values):
        levels = np.floor(values[common] / STEP_MM)
        expected = np.floor(target[common] / STEP_MM)
        return {
            "depthMaeMm": float(np.mean(abs(values[common] - target[common]))),
            "levelMae": float(np.mean(abs(levels - expected))),
        }

    return {"common": int(common.sum()), "before": score(before), "after": score(after)}


def ridge_offsets(target, roi, actual):
    """후면 중앙 36행에서 가장 가까운 2mm 층의 가중 중심을 비교한다."""
    offsets = []
    for columns in (np.arange(57, 86), np.arange(356, 327, -1)):
        for y in range(190, 226):
            line = columns[roi[y, columns]]
            if len(line) < 5 or not np.isfinite(actual[y, line]).all():
                raise ValueError("후면 돌출부 비교 표본이 부족합니다.")
            centers = []
            for field in (target, actual):
                values = field[y, line]
                weight = np.maximum(values - values.max() + STEP_MM, 0)
                centers.append(np.average(line, weights=weight))
            offsets.append((centers[0] - centers[1]) * np.sign(line[0] - 206))
    return np.array(offsets).reshape(2, -1)


def ridge_center_error(target, roi, actual):
    offsets = np.abs(ridge_offsets(target, roi, actual))
    return float(np.mean(offsets))


def shape_ridge(points, ids, shift_mm, relief_mm):
    """r27.137 후면에서 귀 상하단과 측면 후연의 최대 깊이를 보호한다."""
    xyz = points[ids] * 1000
    x, y, z = xyz.T
    width = abs(x)
    back = -z
    peak = np.interp(y, PROFILE_Y, PROFILE_BACK)
    weight = (
        smooth((width - 74.5) / 4)
        * smooth((back - 24) / 10)
        * smooth((y - 804) / 9)
        * smooth((840 - y) / 8)
    )
    result = points.copy()
    result[ids, 0] += (
        np.sign(x) * weight * shift_mm * np.exp(-(((width - 80) / 6) ** 2)) * 0.001
    )
    result[ids, 2] += (
        weight
        * relief_mm
        * np.exp(-(((width - 81) / 5) ** 2))
        * smooth((peak - back - 0.7) / 4)
        * 0.001
    )
    return result.astype(np.float32).astype(float)


def refine_fold(points, ids, shift_mm, relief_mm, outer_mm):
    """후면의 최대 돌출을 보호하며 뿌리 쪽 골과 바깥쪽 경사를 별도로 조절한다."""
    x, y, z = points[ids].T * 1000
    width, back = abs(x), -z
    peak = np.interp(y, PROFILE_Y, PROFILE_BACK)
    weight = (
        smooth((width - 74.5) / 4)
        * smooth((back - 24) / 10)
        * smooth((y - 804) / 9)
        * smooth((840 - y) / 8)
    )
    inner = weight * np.exp(-(((width - 81) / 6) ** 2))
    outer = weight * np.exp(-(((width - 89) / 4) ** 2))
    result = points.copy()
    result[ids, 0] += np.sign(x) * inner * shift_mm * smooth((back - 36) / 7) * 0.001
    result[ids, 2] += 0.001 * (
        inner * relief_mm * smooth((peak - back - 0.35) / 3.5)
        + outer * outer_mm * smooth((peak - back - 3) / 6)
    )
    return result.astype(np.float32).astype(float)
