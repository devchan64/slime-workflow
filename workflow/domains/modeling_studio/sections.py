"""바인드 월드 좌표(m)에서 부위 단면을 측정하고 국소 배율을 보간한다."""

import numpy as np
from scipy.interpolate import PchipInterpolator

from . import anatomy

PROFILE = "sections"
SCULPT = "sectionScale"
MAX_SAMPLES = 96
MAX_OFFSET = 0.03


def axes(points, spec):
    if not isinstance(spec, dict) or not {"start", "end", "widthAxis"} <= spec.keys():
        raise ValueError("단면 양 끝과 폭 방향을 지정하세요.")
    origin, axis, length = anatomy.frame(points, None, spec)
    width = np.asarray(spec["widthAxis"], float)
    if width.shape != (3,) or not np.isfinite(width).all():
        raise ValueError("폭 방향은 유한한 3차원 벡터여야 합니다.")
    width = width - axis * (axis @ width)
    if np.linalg.norm(width) < 1e-8:
        raise ValueError("폭 방향과 길이 축이 평행합니다.")
    width /= np.linalg.norm(width)
    return origin, np.column_stack([axis, width, np.cross(axis, width)]), length


def nearest_outline(local, faces, level):
    """절단 변을 공유하는 삼각형을 따라가며 기준축에 가장 가까운 폐곡선을 고른다."""
    heights = local[:, 0]
    above = heights[faces] > level
    cuts = faces[above.any(1) & ~above.all(1)]
    if not len(cuts):
        raise ValueError("단면이 메시를 지나지 않습니다.")
    ends = cuts[:, [1, 2, 0]]
    crosses = (heights[cuts] > level) != (heights[ends] > level)
    edges = np.column_stack([cuts[crosses], ends[crosses]])
    unique, indices = np.unique(np.sort(edges, axis=1), axis=0, return_inverse=True)
    a, b = local[unique].transpose(1, 0, 2)
    ratio = (level - a[:, 0]) / (b[:, 0] - a[:, 0])
    xy = a[:, 1:] + ratio[:, None] * (b - a)[:, 1:]
    links = [[] for _ in unique]
    for i, j in indices.reshape(-1, 2):
        links[i].append(j)
        links[j].append(i)
    start = int(np.argmin(np.linalg.norm(xy, axis=1)))
    ring = []
    current = start
    while True:
        if len(links[current]) != 2 or len(ring) >= len(unique):
            raise ValueError("단면이 열렸거나 분기합니다.")
        i, j = links[current]
        nxt = j if ring and i == ring[-1] else i
        ring.append(current)
        if nxt == start:
            break
        current = nxt
    return xy[ring]


def measure(points, faces, spec):
    origin, basis, length = axes(points, spec)
    count = spec.get("count", 17)
    if type(count) is not int or not 3 <= count <= MAX_SAMPLES:
        raise ValueError("단면 표본 수를 확인하세요.")
    local = (points - origin) @ basis
    rows = []
    for level in np.linspace(0, length, count):
        xy = nearest_outline(local, faces, level)
        x, y = xy.T
        area = abs(x @ np.roll(y, -1) - y @ np.roll(x, -1)) / 2
        if area < 1e-12:
            raise ValueError("단면 면적이 너무 작습니다.")
        size = np.ptp(xy, axis=0)
        rows.append(dict(distance=float(level), width=float(size[0]), depth=float(size[1]),
                         area=float(area), low=xy.min(0).tolist(), high=xy.max(0).tolist()))
    # 같은 간격에서 네 외곽선의 접선 방향 변화량을 비교한다. 관절 돌출은 별도 판독한다.
    bounds = np.array([row["low"] + row["high"] for row in rows])
    angles = np.arctan(np.diff(bounds, axis=0) * (count - 1) / length)
    turns = np.degrees(abs(np.diff(angles, axis=0))).max(axis=1)
    return dict(samples=rows, turnDegrees=turns.tolist(), peakIndex=int(turns.argmax()) + 1)


def sculpt(points, spec):
    """양 끝은 고정하고 외곽 감쇠를 적용한다. 정점 순서와 스킨 속성은 유지한다."""
    origin, basis, length = axes(points, spec)
    try:
        controls = np.asarray(spec.get("controls"), float)
        radius = float(spec.get("radius"))
    except (TypeError, ValueError) as error:
        raise ValueError("단면 배율 표와 영향 반경이 필요합니다.") from error
    if (controls.ndim != 2 or controls.shape[1] != 5 or not 3 <= len(controls) <= MAX_SAMPLES
            or not np.isfinite(controls).all() or not 0 < radius <= 1
            or controls[0, 0] != 0 or controls[-1, 0] != 1
            or not (np.diff(controls[:, 0]) > 0).all()
            or not (controls[[0, -1], 1:] == 1).all()
            or (abs(controls[:, 1:] - 1) > 0.5).any()):
        raise ValueError("단면 비율과 네 방향 배율, 반경을 확인하세요.")
    local = (points - origin) @ basis
    t = local[:, 0] / length
    radius_fraction = np.linalg.norm(local[:, 1:], axis=1) / radius
    mask = (t > 0) & (t < 1) & (radius_fraction < 1)
    if not mask.any():
        raise ValueError("단면 범위에 정점이 없습니다.")
    # 끝의 기울기도 0이 되도록 동일 배율을 한 번 더 연장한다.
    knots = np.vstack([[-1, 1, 1, 1, 1], controls, [2, 1, 1, 1, 1]])
    scale = PchipInterpolator(knots[:, 0], knots[:, 1:], axis=0)(t[mask])
    xy = local[mask, 1:]
    factors = np.where(xy < 0, scale[:, :2], scale[:, 2:])
    fade = np.clip((1 - radius_fraction[mask]) * 4, 0, 1)
    delta = xy * (factors - 1) * (fade**2 * (3 - 2 * fade))[:, None]
    if np.linalg.norm(delta, axis=1).max() > MAX_OFFSET:
        raise ValueError("단면 이동량이 30mm를 초과합니다.")
    result = points.astype(float, copy=True)
    result[mask] += delta @ basis[:, 1:].T
    return result


def interior_chord(outline: np.ndarray) -> tuple[float, float]:
    """단면 원점이 속한 연속 구간만 측정해 다른 주름과 빈 공간을 제외한다."""
    ring = np.asarray(outline, float)
    if ring.ndim != 2 or ring.shape[1] != 2 or len(ring) < 3 or not np.isfinite(ring).all():
        raise ValueError("유한한 2차원 단면 폐곡선이 필요합니다.")
    following = np.roll(ring, -1, axis=0)
    crosses = (ring[:, 1] > 0) != (following[:, 1] > 0)
    start = ring[crosses]
    delta = following[crosses] - start
    hits = np.sort(start[:, 0] - start[:, 1] * delta[:, 0] / delta[:, 1])
    left = np.searchsorted(hits, 0)
    if left % 2 == 0 or left >= len(hits) or hits[left] <= 0:
        raise ValueError("단면 원점이 내부에 없습니다.")
    return float(hits[left-1]), float(hits[left])
