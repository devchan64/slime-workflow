"""측면 투영에서 지정한 띠의 위아래 정상 표면을 연결한다. 거리 단위는 mm다."""

import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates

from scripts import ear_primary_review as review
from workflow.domains.modeling_studio import mannequin_head as head

TEMPLE = (187, 152, 263, 177)


def displacement(depth, mask, box, *, fill_mm, trim_mm):
    """유효한 두 경계가 있는 열만 보간한다. 0으로 지정한 방향은 건드리지 않는다."""
    left, top, right, bottom = box
    if not (0 <= left < right < depth.shape[1] and 0 <= top < bottom < depth.shape[0]):
        raise ValueError("투영 범위를 확인하세요.")
    if not (0 <= fill_mm <= 4 and 0 <= trim_mm <= 4):
        raise ValueError("메움·절삭 한도는 각각 0~4mm입니다.")
    region = np.s_[top : bottom + 1, left : right + 1]
    strip = depth[region]
    valid = mask[region].all(0) & np.isfinite(strip).all(0)
    t = np.linspace(0, 1, len(strip))[:, None]
    target = strip[0] * (1 - t) + strip[-1] * t
    y, x = np.indices(strip.shape)
    weight = head.smooth(np.minimum(y, bottom - top - y) / 6) * head.smooth(
        np.minimum(x, right - left - x) / 10
    )
    result = np.zeros_like(depth, dtype=float)
    result[region] = np.where(
        valid, weight * np.clip(target - strip, -trim_mm, fill_mm), 0
    )
    return result


def apply(points, faces, mirror, views, shape, *, box=TEMPLE, fill_mm=3, trim_mm=0):
    """가장 가까운 피부만 카메라 깊이 방향으로 이동하고 반대편에는 대칭 변위를 적용한다."""
    slot = review.SIDE
    world = head.world(points) * 1000
    depth, mask = review.projected(world, faces, views, slot, shape)
    shift = displacement(depth, mask, box, fill_mm=fill_mm, trim_mm=trim_mm)
    origin, axes = review.camera(slot, views)
    pixel = world @ axes.T + origin
    uv = pixel[:, [1, 0]].T
    error = abs(map_coordinates(depth, uv, order=1) - pixel[:, 2])
    valid = shift != 0
    target = map_coordinates(depth + shift, uv, order=1)
    offset = np.clip(target - pixel[:, 2], -trim_mm, fill_mm)
    offset *= map_coordinates(valid.astype(float), uv, order=1) * head.smooth(
        (1.5 - error) / 0.7
    )
    limit = np.full(len(points), np.inf)
    for other in (review.FRONT, review.REAR):
        _, outline = review.projected(world, faces, views, other, shape)
        center, basis = review.camera(other, views)
        coords = (world @ basis.T + center)[:, [1, 0]].T
        margin = map_coordinates(distance_transform_edt(outline), coords, order=1)
        limit = np.minimum(
            limit,
            np.maximum(0, np.minimum(margin, margin[mirror]) - 1)
            / np.linalg.norm(basis[0]),
        )
    offset = np.clip(offset, -limit, limit)
    if np.any((offset != 0) & (offset[mirror] != 0)):
        raise ValueError("투영 패치가 대칭 중심을 가로지릅니다.")
    step = offset[:, None] * np.linalg.inv(axes)[:, 2] * [1.55, -1.55, 1.55]
    return points + step + step[mirror] * [-1, 1, 1]
