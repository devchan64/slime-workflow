"""절개선과 측면·뒤사선의 서로 다른 가시 윤곽을 같은 높이에서 비교한다."""

import numpy as np
from scipy.ndimage import map_coordinates

from scripts.ear_view_limits import (
    CENTERS,
    CROP_HALF,
    CROP_TOP,
    REAR_SLOT,
    SIDE_SLOT,
    diagnose,
    projection_matrix,
    side_ray,
)
from workflow.domains.modeling_studio import depth_contours as dc
from workflow.domains.modeling_studio import head_sheet
from workflow.domains.modeling_studio import trial_review as trial

OFFSET = (dc.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2
WIDTHS_MM = np.arange(50, 111, 0.1)
MIRROR = np.array([-1, 1, 1])


def pixels(points, slot, view):
    projected = dc.project(points * 0.001, slot, view)
    projected[:, 1] -= OFFSET
    return projected


def support(samples, views, masks):
    """모든 시점의 전경 지지 수를 기록한다. 가림이 있어도 외곽 안쪽은 허용한다."""
    if [v[trial.SLOT] for v in views] != list(range(8)) or len(masks) != 8:
        raise ValueError("8방향 원화가 필요합니다.")
    votes = np.zeros(len(samples), np.uint8)
    for i, v in enumerate(views):
        xy = pixels(samples, i, v)
        votes += map_coordinates(masks[i].astype(np.uint8), xy[:, 1::-1].T, order=0)
    return votes


def rear_crossing(rim, height):
    """반개구간으로 정점 중복을 피하고 교점이 둘이 아니면 판단을 보류한다."""
    a, b = rim.transpose(1, 0, 2)
    crossing = (a[:, 1] < height) != (b[:, 1] < height)
    if crossing.sum() != 2:
        return None
    a, b = a[crossing], b[crossing]
    hits = a + (b - a) * ((height - a[:, 1]) / (b[:, 1] - a[:, 1]))[:, None]
    return hits[hits[:, 2].argmin()]


def symmetric_limit(ray, views, masks):
    """광선을 따라 좌우 모두 8방향 실제 마스크를 통과하는 가장 먼 표본을 찾는다."""
    origin, direction = ray
    grid = origin + WIDTHS_MM[:, None] * direction
    valid = (support(grid, views, masks) == 8) & (
        support(grid * MIRROR, views, masks) == 8
    )
    if not valid.any():
        return None
    return grid[valid][-1] * MIRROR


def sections(rim, views, masks):
    matrices = [projection_matrix(i, v) for i, v in enumerate(views)]
    result = []
    for row in diagnose(views, masks)["rows"]:
        pixel = np.array(
            [CENTERS[SIDE_SLOT] - CROP_HALF + row["x"], CROP_TOP + row["row"]]
        )
        side = symmetric_limit(side_ray(pixel, matrices[SIDE_SLOT]), views, masks)
        if side is None:
            result.append({"row": row["row"], "sideLimitMm": None})
            continue
        root = rear_crossing(rim, side[1])
        record = {
            "row": row["row"],
            "sideLimitMm": side.tolist(),
            "rootMm": None,
            "overhangMm": None,
            "obliqueLimitMm": None,
            "samePointGapPx": None,
        }
        if root is not None:
            record.update(rootMm=root.tolist(), overhangMm=float(root[2] - side[2]))
        rear = row["limits"][0]["samePointRear"]
        if rear is not None:
            pixel = np.array(
                [
                    CENTERS[REAR_SLOT] - CROP_HALF + rear["referenceStartPx"],
                    CROP_TOP + rear["row"],
                ]
            )
            limit = symmetric_limit(side_ray(pixel, matrices[REAR_SLOT]), views, masks)
            record.update(
                samePointGapPx=rear["shortfallPx"],
                obliqueLimitMm=None if limit is None else limit.tolist(),
            )
        result.append(record)
    return result
