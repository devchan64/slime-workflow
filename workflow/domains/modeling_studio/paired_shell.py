"""두 상대 깊이장의 외곽·상단·하단만 공유하는 단일 열린 곡면을 만든다."""

import numpy as np
from scipy.ndimage import gaussian_filter

from . import geometry, modeling, surface, topology


def relief(values):
    """결측 영역은 가중 평활화하고 양쪽의 깊이 기준점 차이를 제거한다."""
    valid = np.isfinite(values)
    weight = gaussian_filter(valid.astype(float), 1.3)
    if np.min(weight) < 0.001:
        raise ValueError("등고선을 복원할 표본이 부족합니다.")
    smoothed = gaussian_filter(np.where(valid, values, 0), 1.3) / weight
    lo, hi = np.percentile(smoothed, [5, 95])
    if hi <= lo:
        raise ValueError("상대 깊이 변화가 없습니다.")
    return np.clip((smoothed - (lo + hi) / 2) / (hi - lo), -0.65, 0.65)


def join(xy, front, rear, span):
    """가로 첫 열을 이륜 외곽으로 사용한다. 마지막 열의 두 정점열은 뿌리 쪽에 열어 둔다."""
    h, w = front.shape
    if (
        min(h, w) < 4
        or rear.shape != front.shape
        or xy.shape != (h, w, 2)
        or not np.isfinite(span)
        or span <= 0
    ):
        raise ValueError("격자와 임시 두께를 확인하세요.")
    if (
        not np.isfinite(xy).all()
        or not np.all(np.diff(xy[:, :, 0], axis=1) > 0)
        or not np.all(np.diff(xy[:, :, 1], axis=0) > 0)
        or np.ptp(xy[:, :, 1], axis=1).max() > 1e-8
    ):
        raise ValueError("뒤집힌 격자는 연결할 수 없습니다.")
    i, j = np.indices((h, w))
    dist = np.minimum(np.minimum(i, h - 1 - i), j)
    seam = dist == 0
    t = np.clip(dist / 5, 0, 1)
    taper = np.sqrt(t * (2 - t))
    a, b = relief(front), relief(rear)
    center = span * 0.3 * (a - b)
    half = span * (0.5 + 0.3 * (a + b)) * taper
    xyz = np.dstack([xy, center + half])
    other = np.dstack([xy, center - half])
    vertices = np.vstack([xyz.reshape(-1, 3), other[~seam]])
    first = np.arange(h * w).reshape(h, w)
    second = first.copy()
    second[~seam] = np.arange(h * w, len(vertices))

    def sheet(ids):
        a, b, c, d = ids[:-1, :-1], ids[1:, :-1], ids[:-1, 1:], ids[1:, 1:]
        # 바깥쪽 위·아래 모서리에 양면이 중복되는 삼각형을 만들지 않는다.
        split = np.zeros(a.shape, bool)
        split[-1, 0] = True
        u = np.stack([a, b, d], axis=2)
        v = np.stack([a, d, c], axis=2)
        u[split] = np.stack([a, b, c], axis=2)[split]
        v[split] = np.stack([c, b, d], axis=2)[split]
        return np.vstack([u.reshape(-1, 3), v.reshape(-1, 3)])

    faces = np.vstack([sheet(first), sheet(second)[:, ::-1]])
    return vertices, faces, first, second


def serialize(vertices, faces):
    model = geometry.StudioBinaryModel()
    points = (vertices - vertices.mean(axis=0)) * np.array([0.001, -0.001, 0.001])
    modeling.append_mesh_geometry(
        model, "FrontBackShell", points, faces, [0.8, 0.68, 0.51, 1]
    )
    blob = model.serialize_binary_model()
    saved = geometry.parse_binary_model(blob, readonly=True)
    p, f = surface.read_part(saved, 0)[2:4]
    _edges, counts, wrong = surface.edge_table(f)
    if wrong or np.any(counts > 2) or topology.self_intersections(p, f)["count"]:
        raise ValueError("앞뒤 연결에 교차 또는 비정상 면이 있습니다.")
    return blob, int(np.sum(counts == 1))


def contour_segments(grid, values):
    """격자를 삼각형으로 나누고 각 높이를 통과하는 선분을 보간한다."""
    points = np.dstack([grid, relief(values)])
    a, b, c, d = points[:-1, :-1], points[1:, :-1], points[:-1, 1:], points[1:, 1:]
    triangles = np.concatenate(
        [np.stack(t, 2).reshape(-1, 3, 3) for t in [(a, b, d), (a, d, c)]]
    )
    other = np.roll(triangles, 1, axis=1)
    for level in np.arange(-6, 7) / 10:
        crosses = (triangles[:, :, 2] < level) != (other[:, :, 2] < level)
        start = triangles[crosses]
        delta = other[crosses] - start
        ratio = (level - start[:, 2]) / delta[:, 2]
        yield from (start[:, :2] + ratio[:, None] * delta[:, :2]).reshape(-1, 2, 2)


def place_profile(vertices, indices, bounds):
    """앞뒤에 같은 깊이 이동과 배율을 적용한다. 행마다 귀 바깥에서 뿌리로 갈수록 전방에 놓는다."""
    from scipy.ndimage import gaussian_filter1d

    if (
        bounds.shape != (len(indices), 2)
        or not np.isfinite(bounds).all()
        or np.any(bounds[:, 1] <= bounds[:, 0])
    ):
        raise ValueError("측면 경계를 확인하세요.")
    rows = vertices[indices]
    if np.ptp(rows[:, :, 1], axis=1).max() > 1e-8 or len(np.unique(indices)) != len(
        vertices
    ):
        raise ValueError("같은 높이의 앞뒤 정점이 필요합니다.")
    # 정면에서 보이는 귀 폭을 측면으로 기울인 뒤 원본 깊이 굴곡을 보존한다.
    x = rows[:, :, 0]
    depth = rows[:, :, 2] + 1.5 * (x - x.min(axis=1, keepdims=True))
    width = np.ptp(depth, axis=1)
    if np.any(width <= 0):
        raise ValueError("측면 투영 폭이 부족합니다.")
    raw = np.ptp(bounds, axis=1) / width
    scale = 0.75 * raw + 0.25 * gaussian_filter1d(raw, 3)
    center = bounds.mean(axis=1) - scale * (depth.max(1) + depth.min(1)) / 2
    offset = 0.75 * center + 0.25 * gaussian_filter1d(center, 2)
    result = vertices.astype(float, copy=True)
    result[indices, 2] = depth * scale[:, None] + offset[:, None]
    if not np.isfinite(result).all():
        raise ValueError("측면 투영 폭이 부족합니다.")
    return result
