"""측면 후연을 지나는 광선 위에서 대칭 원화 외곽이 허용하는 거리의 상한을 구한다."""

import numpy as np

from scripts.ear_section_trace import REAR_RIM_MARKS, REAR_SLOT
from scripts.review_ear_landmarks import (
    CENTERS,
    CROP_HALF,
    CROP_TOP,
    LATERAL_LIMIT_MM,
    SIDE_POSTERIOR,
    SIDE_SLOT,
)
from workflow.domains.modeling_studio import depth_contours, head_sheet

PIXEL_MARGIN = 0.5
SENSITIVITY_MARGIN = 2.5
AXIS_EPSILON = 1e-8


def projection_matrix(slot, view):
    """고정 직교 카메라에서 mm 단위 좌표를 머리 시트 픽셀로 변환한다."""
    probes = np.vstack([np.zeros(3), 0.001 * np.eye(3)])
    pixels = depth_contours.project(probes, slot, view)[:, :2]
    pixels[:, 1] -= (depth_contours.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2
    return pixels[0], (pixels[1:] - pixels[0]).T


def side_ray(pixel, projection):
    """화면 왼쪽 귀에서 음의 X축 거리 1mm당 Y·Z 변화량을 계산한다."""
    origin, matrix = projection
    yz = matrix[:, 1:]
    if abs(np.linalg.det(yz)) < AXIS_EPSILON:
        raise ValueError("측면 투영으로 깊이를 역산할 수 없습니다.")
    return np.r_[0.0, np.linalg.solve(yz, pixel - origin)], np.r_[
        -1.0, np.linalg.solve(yz, matrix[:, 0])
    ]


def width_bound(ray, projections, masks, margin):
    """같은 행의 외곽 범위만 교차한다. 내부 구멍과 다른 면에 의한 가림은 별도 검수한다."""
    start, direction = ray
    low, high = 0.0, np.inf
    limiting = None
    if not np.isfinite(margin) or margin < 0:
        raise ValueError("픽셀 허용량을 확인하세요.")
    for slot, ((origin, matrix), mask) in enumerate(
        zip(projections, masks, strict=True)
    ):
        for sign in (1, -1):
            mirror = np.array([sign, 1, 1])
            x, y = origin + matrix @ (start * mirror)
            dx, dy = matrix @ (direction * mirror)
            if abs(dy) > AXIS_EPSILON:
                raise ValueError("높이가 고정된 수평 카메라만 지원합니다.")
            row = round(y)
            if not 0 <= row < len(mask) or not mask[row].any():
                raise ValueError("대응하는 원화 행이 없습니다.")
            columns = np.flatnonzero(mask[row])
            left, right = columns[0] - margin, columns[-1] + margin
            if abs(dx) < AXIS_EPSILON:
                if not left <= x <= right:
                    return {"feasible": False, "slot": slot, "maxWidthMm": None}
                continue
            lower, upper = sorted(((left - x) / dx, (right - x) / dx))
            low = max(low, lower)
            if upper < high:
                high = upper
                limiting = slot
    if not np.isfinite(high):
        raise ValueError("폭을 제한하는 시점이 없습니다.")
    return {
        "feasible": bool(low <= high),
        "slot": limiting,
        "maxWidthMm": float(high) if low <= high else None,
    }


def rear_reach(ray, projection, maximum):
    """측면 표식과 뒤사선 시작선이 같은 점일 때만 유효한 도달 한계다. 표식 밖은 외삽하지 않는다."""
    if maximum is None:
        return None
    origin, matrix = projection
    start, direction = ray
    x, y = origin + matrix @ start - [CENTERS[REAR_SLOT] - CROP_HALF, CROP_TOP]
    dx, dy = matrix @ direction
    rows, starts, _ = np.array(REAR_RIM_MARKS).T
    if not rows[0] <= y <= rows[-1] or abs(dy) > AXIS_EPSILON or dx <= AXIS_EPSILON:
        return None
    target = np.interp(y, rows, starts)
    limit = x + dx * maximum
    return {
        "row": float(y),
        "referenceStartPx": float(target),
        "requiredWidthMm": float((target - x) / dx),
        "maximumStartPx": float(limit),
        "shortfallPx": float(max(0, target - limit)),
    }


def diagnose(views, masks):
    projections = [projection_matrix(i, view) for i, view in enumerate(views)]
    rows = []
    for y, x in SIDE_POSTERIOR:
        pixel = np.array([CENTERS[SIDE_SLOT] - CROP_HALF + x, CROP_TOP + y])
        ray = side_ray(pixel, projections[SIDE_SLOT])
        bounds = []
        for margin in (PIXEL_MARGIN, SENSITIVITY_MARGIN):
            result = width_bound(ray, projections, masks, margin)
            maximum = result["maxWidthMm"]
            front = width_bound(ray, projections[:1], masks[:1], margin)
            bounds.append(
                {
                    **result,
                    "marginPx": margin,
                    "frontOnlyRear": rear_reach(
                        ray, projections[REAR_SLOT], front["maxWidthMm"]
                    ),
                    "samePointRear": rear_reach(ray, projections[REAR_SLOT], maximum),
                    "allowsThreshold": maximum is not None
                    and maximum > LATERAL_LIMIT_MM,
                }
            )
        rows.append({"row": y, "x": x, "limits": bounds})
    return {"thresholdMm": LATERAL_LIMIT_MM, "rows": rows}
