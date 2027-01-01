"""바인드 자세의 부품 쌍별 교차. 의도적 연결부도 제외하지 않고 기준본과 비교한다."""

from itertools import combinations
from functools import cached_property

import numpy as np

from .topology import candidates, dot, intersects

CROSSING = "crossing"
CONTACT = "contact"
CONTAINED = "contained"
MAX_PAIRS = 4096
RAY = np.array([1.0, 0.3713906763541037, 0.6180339887498948])


def inside_closed(point, triangles):
    """닫힌 표면과 교차하지 않는 점에서 반직선을 쏴 홀짝을 센다."""
    a, b, c = triangles.transpose(1, 0, 2)
    u, v = b - a, c - a
    p = np.cross(RAY, v)
    det = dot(u, p)
    ok = abs(det) > 1e-18
    delta = point - a
    q = np.cross(delta, u)
    with np.errstate(divide="ignore", invalid="ignore"):
        x = dot(delta, p) / det
        y = (q @ RAY) / det
        t = dot(v, q) / det
    hits = t[ok & (x >= 0) & (y >= 0) & (x + y <= 1) & (t > 0)]
    return len(np.unique(hits.round(11))) % 2 == 1


def closed(faces):
    edges = np.sort(
        np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1
    )
    return bool(np.all(np.unique(edges, axis=0, return_counts=True)[1] == 2))


def straddles(triangles, planes, eps):
    normal = np.cross(planes[:, 1] - planes[:, 0], planes[:, 2] - planes[:, 0])
    heights = dot(triangles - planes[:, :1], normal[:, None])
    tol = eps * np.linalg.norm(normal, axis=1)
    return (heights.min(1) < -tol) & (heights.max(1) > tol)


def cross_candidates(first, second, eps):
    """두 부품 사이만 비교한다. 각 면의 축 정렬 상자를 감싸는 정육면체로 후보를 좁힌다."""
    from scipy.spatial import cKDTree
    from .topology import BATCH, PAIR_LIMIT

    def boxes(triangles):
        low, high = triangles.min(1), triangles.max(1)
        return low, high, (low + high) * 0.5, (high - low).max(1) * 0.5

    low, high, center, radius = boxes(first)
    other_low, other_high, other_center, other_radius = boxes(second)
    tree = cKDTree(other_center)
    distance = radius + other_radius.max() + eps
    total = 0
    # 한 번에 반환되는 인덱스 수를 제한한다. 양쪽 면이 모두 길어도 한도를 넘지 않는다.
    group = max(1, min(2048, BATCH * 8 // len(second)))
    for start in range(0, len(first), group):
        stop = start + group
        rows = tree.query_ball_point(center[start:stop], distance[start:stop], p=np.inf)
        counts = np.fromiter(map(len, rows), dtype=int)
        total += counts.sum()
        if total > PAIR_LIMIT:
            raise ValueError("교차 후보가 너무 많습니다. 부위를 분리하세요.")
        if not counts.any():
            continue
        left = np.repeat(np.arange(start, start + len(rows)), counts)
        right = np.concatenate(rows).astype(int)
        for i in range(0, len(left), BATCH):
            a, b = left[i : i + BATCH], right[i : i + BATCH]
            keep = (
                (low[a] <= other_high[b] + eps) & (other_low[b] <= high[a] + eps)
            ).all(1)
            if keep.any():
                yield a[keep], b[keep] + len(first)


class _Part:
    """같은 자세에서 여러 쌍이 참조하는 경계와 폐쇄 판정을 한 번만 구한다."""

    def __init__(self, geometry):
        self.points, self.faces = geometry

    @cached_property
    def low(self):
        return self.points.min(0)

    @cached_property
    def high(self):
        return self.points.max(0)

    @cached_property
    def bounds(self):
        triangles = self.points[self.faces]
        return triangles.min(1), triangles.max(1)

    @cached_property
    def is_closed(self):
        return closed(self.faces)


def pair_contact(first, second, *, cross_only=False):
    return _pair_contact(_Part(first), _Part(second), cross_only=cross_only)


def _pair_contact(first, second, *, cross_only):
    low = np.maximum(first.low, second.low)
    high = np.minimum(first.high, second.high)
    eps = 1e-10
    if np.any(low > high + eps):
        return None
    parts = []
    ids = []
    for part in (first, second):
        lower, upper = part.bounds
        indices = np.flatnonzero(((upper >= low - eps) & (lower <= high + eps)).all(1))
        ids.append(indices)
        parts.append(part.points[part.faces[indices]])
    hits = through = 0
    sample = None
    split = len(parts[0])
    if split and len(parts[1]):
        pairs = (
            cross_candidates(*parts, eps)
            if cross_only
            else candidates(np.vstack(parts), eps)
        )
        for i, j in pairs:
            a, b = np.minimum(i, j), np.maximum(i, j)
            mask = (a < split) & (b >= split)
            if not mask.any():
                continue
            a, b = a[mask], b[mask] - split
            x, y = parts[0][a], parts[1][b]
            k = intersects(x, y, eps)
            if not len(k):
                continue
            crossing = straddles(x[k], y[k], eps) & straddles(y[k], x[k], eps)
            if sample is None or (not through and crossing.any()):
                t = k[np.argmax(crossing)]
                sample = [int(ids[0][a[t]]), int(ids[1][b[t]])]
            hits += len(k)
            through += int(crossing.sum())
    if hits:
        return {
            "kind": CROSSING if through else CONTACT,
            "hits": hits,
            "transverse": through,
            "faces": sample,
        }
    for index, (inner, outer) in enumerate(((first, second), (second, first))):
        v, f = outer.points, outer.faces
        point = inner.points[inner.faces[0, 0]]
        if (
            np.all(point > outer.low)
            and np.all(point < outer.high)
            and outer.is_closed
            and inside_closed(point, v[f])
        ):
            return {"kind": CONTAINED, "inner": index, "hits": 0}
    return None


def geometry(model):
    transforms = model.calculate_world_transforms()
    parts = []
    for node, _, v, f in model.collect_mesh_parts():
        matrix = transforms[node]
        parts.append((v @ matrix[:3, :3].T + matrix[:3, 3], f.astype(int)))
    return parts


def inspect(parts, selected, *, cross_only=False):
    if len(parts) * (len(parts) - 1) // 2 > MAX_PAIRS:
        raise ValueError("부품 쌍 검사 한도를 초과했습니다.")
    prepared = [_Part(part) for part in parts]
    records = []
    for a, b in combinations(range(len(parts)), 2):
        if a not in selected and b not in selected:
            continue
        contact = _pair_contact(prepared[a], prepared[b], cross_only=cross_only)
        if contact:
            records.append({"parts": [a, b], **contact})
    return records


def compare(before, after, selected):
    old = geometry(before)
    new = geometry(after)
    baseline = inspect(old, selected)
    modified = {
        i
        for i in selected
        if not all(np.array_equal(x, y) for x, y in zip(old[i], new[i]))
    }
    current = inspect(new, selected) if modified else baseline
    known = {tuple(row["parts"]) for row in baseline if row["kind"] != CONTACT}
    added = [
        row["parts"]
        for row in current
        if row["kind"] != CONTACT and tuple(row["parts"]) not in known
    ]
    return {"before": baseline, "after": current, "newPenetrations": added}
