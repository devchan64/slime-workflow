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


def fair_temple(
    points, faces, mirror, views, *, release_x=193, steps=22, restore_width=False
):
    """정면 적층 두상의 귀 위 띠를 완화한다. 호출부에서 원본과 정합본의 외곽을 검증한다."""
    from scipy.sparse import coo_matrix

    origin, axes = review.camera(review.SIDE, views)
    world = head.world(points) * 1000
    x, y = (world @ axes.T + origin)[:, :2].T
    region = (
        head.smooth((30 - abs(y - 165)) / 15)
        * head.smooth((105 - abs(x - 192)) / 30)
        * head.smooth((abs(world[:, 0]) - 56) / 8)
    )
    # 귀 쪽은 행마다 가장 넓은 지점을 고정하고 관자놀이 쪽에서만 제약을 푼다.
    rows = np.unique(np.rint(y), return_inverse=True)[1]
    widest = np.zeros(rows.max() + 1)
    np.maximum.at(widest, rows, abs(points[:, 0]))
    gap = widest[rows] - abs(points[:, 0])
    weight = region * np.maximum(
        head.smooth((gap - 1.25) / 2.5), head.smooth((x - release_x) / 20)
    )
    if restore_width:
        weight = region * head.smooth((y - 145) / 10) * head.smooth((181 - y) / 12)
    weight = np.minimum(weight, weight[mirror])
    active = np.flatnonzero(weight)
    # 닫힌 삼각망에서 각 방향의 변은 한 면에 한 번씩 나온다.
    edges = (faces.ravel(), np.roll(faces, 1, axis=1).ravel())
    graph = coo_matrix((np.ones(faces.size), edges), shape=(len(points), len(points)))
    neighbors = graph.tocsr()[active]
    degree = np.asarray(neighbors.sum(axis=1))
    result = points.copy()
    for _ in range(steps):
        delta = neighbors @ result / degree - result[active]
        result[active] += 0.55 * weight[active, None] * delta
    if restore_width:
        # r27.1 귀 위의 수축을 양쪽에 최대 1.5mm씩 복원한다.
        lift = region * np.exp(-(((y - 161) / 8) ** 2)) * head.smooth((216 - x) / 40)
        result[:, 0] += (
            np.sign(points[:, 0]) * 1.5 * 1.55 * np.minimum(lift, lift[mirror])
        )
    result[active] = (result[active] + result[mirror[active]] * [-1, 1, 1]) / 2
    return result
