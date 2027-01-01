"""삼각형 표면의 자기 교차 검사와 사각형 원본 생성. 부위 경계는 넘지 않는다."""

import numpy as np
from scipy.spatial import cKDTree

QUAD = "quadRetopo"
QUAD_DATA = "studioQuadTopology"
PAIR_MODE = "pair"
FULL_MODE = "full"
PAIR_LIMIT = 8000000
BATCH = 32768
PARTITION_SIZE = 250000
MAX_PARTITIONS = 16


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def candidates(triangles, eps):
    """큰 메시를 겹치는 구간으로 나누고 두 면의 최소 좌표 중 큰 쪽이 속한 구간만 보고한다."""
    if len(triangles) <= PARTITION_SIZE:
        yield from _local_candidates(triangles, eps)
        return
    count = min(MAX_PARTITIONS, (len(triangles) + PARTITION_SIZE - 1) // PARTITION_SIZE)
    axis = np.ptp(triangles.reshape(-1, 3), axis=0).argmax()
    low = triangles[:, :, axis].min(axis=1)
    high = triangles[:, :, axis].max(axis=1)
    cuts = np.unique(np.quantile(low, np.arange(1, count) / count))
    for start, end in zip(np.r_[-np.inf, cuts], np.r_[cuts, np.inf]):
        indices = np.flatnonzero((high + eps >= start) & (low < end))
        for first, second in _local_candidates(triangles[indices], eps):
            a, b = indices[first], indices[second]
            keep = np.maximum(low[a], low[b]) >= start
            if keep.any():
                yield a[keep], b[keep]


def _local_candidates(triangles, eps):
    """삼각형을 감싸는 정육면체의 반경별로 묶어 긴 면 한 개가 탐색 범위를 키우지 않게 한다."""
    low, high = triangles.min(1), triangles.max(1)
    center = (low + high) * 0.5
    radius = (high - low).max(1) * 0.5
    bands = np.frexp(radius)[1]
    groups = []
    total = 0
    for band in np.unique(bands):
        indices = np.flatnonzero(bands == band)
        groups.append((indices, cKDTree(center[indices]), radius[indices].max()))
    for i, (indices, tree, size) in enumerate(groups):
        for other, other_tree, other_size in groups[: i + 1]:
            distance = size + other_size + eps
            total += tree.count_neighbors(other_tree, distance, p=np.inf)
            if total > PAIR_LIMIT * 2:
                raise ValueError("교차 후보가 너무 많습니다. 부위를 분리하세요.")
            if tree is other_tree:
                pairs = indices[
                    tree.query_pairs(distance, p=np.inf, output_type="ndarray")
                ]
            else:
                matches = tree.sparse_distance_matrix(
                    other_tree, distance, p=np.inf, output_type="coo_matrix"
                )
                pairs = np.column_stack([indices[matches.row], other[matches.col]])
            for start in range(0, len(pairs), BATCH):
                a, b = pairs[start : start + BATCH].T
                keep = ((low[a] <= high[b] + eps) & (low[b] <= high[a] + eps)).all(1)
                if keep.any():
                    yield a[keep], b[keep]


def intersects(a, b, eps):
    """분리축 검사. 같은 평면의 면에는 면 내에서 엣지에 수직인 축도 검사한다."""
    ea = np.roll(a, -1, axis=1) - a
    eb = np.roll(b, -1, axis=1) - b
    na = np.cross(ea[:, 0], ea[:, 1])
    nb = np.cross(eb[:, 0], eb[:, 1])
    active = np.arange(len(a))
    for axis in (na, nb):
        x, y = dot(a[active], axis[active, None]), dot(b[active], axis[active, None])
        tol = eps * np.linalg.norm(axis[active], axis=1)
        active = active[(x.min(1) <= y.max(1) + tol) & (y.min(1) <= x.max(1) + tol)]
        if not len(active):
            return active
    axes = np.concatenate(
        [
            np.cross(ea[active, :, None], eb[active, None, :]).reshape(-1, 9, 3),
            np.cross(na[active, None], ea[active]),
            np.cross(nb[active, None], eb[active]),
        ],
        axis=1,
    )
    x = a[active] @ axes.transpose(0, 2, 1)
    y = b[active] @ axes.transpose(0, 2, 1)
    tol = eps * np.linalg.norm(axes, axis=2)
    return active[((x.min(1) <= y.max(1) + tol) & (y.min(1) <= x.max(1) + tol)).all(1)]


def self_intersections(points, faces):
    """정상 공유점·공유변을 제외하고 같은 부위의 겹침과 비인접 접촉을 보고한다."""
    triangles = points[faces].astype(float)
    eps = max(np.ptp(points, axis=0).max() * 1e-10, 1e-12)
    total = 0
    examples = []
    for i, j in candidates(triangles, eps):
        a, b = triangles[i], triangles[j]
        shared = faces[i, :, None] == faces[j, None, :]
        mask = shared.any(2)
        shared_count = mask.sum(1)
        # 공통 변 주변의 극소 삼각형은 전역 거리 허용치보다 얇을 수 있다.
        # 두 평면이 다르면 교집합은 공통 변뿐이다. 동일 평면에서 같은 쪽일 때만 겹친다.
        edge_ids = np.flatnonzero(shared_count == 2)
        edge_hits = []
        if len(edge_ids):
            start, end = (
                a[edge_ids][mask[edge_ids]].reshape(-1, 2, 3).transpose(1, 0, 2)
            )
            side_a = a[edge_ids][~mask[edge_ids]] - start
            side_b = b[edge_ids][~shared.any(1)[edge_ids]] - start
            normal_a = np.cross(end - start, side_a)
            normal_b = np.cross(end - start, side_b)
            coplanar = abs(dot(normal_a, side_b)) <= eps * np.linalg.norm(
                normal_a, axis=1
            )
            edge_hits = edge_ids[coplanar & (dot(normal_a, normal_b) > 0)]
        vertex_ids = np.flatnonzero(shared_count == 1)
        # 공유점 자체의 접촉만 제외한다. 잘라낸 간격을 허용치로 다시 합치지 않는다.
        for tri, common in ((a, mask), (b, shared.any(1))):
            tri[vertex_ids] += (
                common[vertex_ids, :, None]
                * (tri[vertex_ids].mean(1, keepdims=True) - tri[vertex_ids])
                * 1e-7
            )
        separate = np.flatnonzero(shared_count == 0)
        hits = np.concatenate(
            [
                np.flatnonzero(shared_count == 3),
                np.asarray(edge_hits, dtype=int),
                vertex_ids[intersects(a[vertex_ids], b[vertex_ids], 0.0)],
                separate[intersects(a[separate], b[separate], eps)],
            ]
        )
        total += len(hits)
        for k in hits[: 12 - len(examples)]:
            examples.append(
                {
                    "faces": [int(i[k]), int(j[k])],
                    "center": ((a[k] + b[k]).mean(0) / 2).tolist(),
                }
            )
    return {"count": total, "examples": examples, "tolerance": float(eps)}


def pair_triangles(points, faces, max_angle, protected=()):
    """반대 방향의 공유 변을 제거한다. 볼록성, 법선 차이와 직각·정방형 근접도를 함께 평가한다."""
    directed = np.vstack([np.roll(faces, -i, axis=1) for i in range(3)])
    keys = np.sort(directed[:, :2], axis=1)
    order = np.lexsort(keys.T)
    same = (np.diff(keys[order], axis=0) == 0).all(1)
    starts = np.flatnonzero(same & ~np.r_[False, same[:-1]] & ~np.r_[same[1:], False])
    left, right = order[starts], order[starts + 1]
    a, b, c = directed[left].T
    d, e, f = directed[right].T
    loops = np.column_stack([a, f, b, c])
    vertices = points[loops]
    edges = np.roll(vertices, -1, axis=1) - vertices
    lengths = np.linalg.norm(edges, axis=2)
    unit = edges / np.maximum(lengths[:, :, None], 1e-20)
    prev = np.roll(unit, 1, axis=1)
    corners = np.cross(prev, unit)
    normals = corners / np.maximum(
        np.linalg.norm(corners, axis=2, keepdims=True), 1e-20
    )
    alignment = dot(normals[:, 1], normals[:, 3])
    convex = (dot(normals, normals[:, 1:2]) > 0).all(1)
    skew = abs(dot(prev, unit)).max(1)
    ratio = lengths.min(1) / np.maximum(lengths.max(1), 1e-20)
    valid = (
        (a == e)
        & (b == d)
        & convex
        & (alignment >= np.cos(np.deg2rad(max_angle)))
        & (skew < 0.87)
        & (ratio > 0.18)
    )
    if protected:
        # 지정된 해부학적 엣지가 두 삼각형 사이의 숨겨진 대각선으로 사라지지 않게 한다.
        keys = np.minimum(a, b) * len(points) + np.maximum(a, b)
        forbidden = [
            min(u, v) * len(points) + max(u, v)
            for ring in protected
            for u, v in zip(ring, ring[1:] + ring[:1])
        ]
        valid &= ~np.isin(keys, forbidden)
    scores = skew + 0.35 * (1 - ratio) + 0.8 * (1 - alignment)
    ranked = np.flatnonzero(valid)
    ranked = ranked[np.argsort(scores[ranked], kind="stable")]
    pairs = np.column_stack([left, right]) % len(faces)
    # 먼저 가장 직각에 가까운 쌍을 고른 뒤, 고립 삼각형 두 장 사이의 한 쌍을 두 쌍으로 바꾼다.
    partner = np.full(len(faces), -1)
    neighbors = [[] for _ in faces]
    for k in ranked:
        i, j = pairs[k]
        neighbors[i].append((j, k))
        neighbors[j].append((i, k))
        if partner[i] < 0 and partner[j] < 0:
            partner[i] = partner[j] = k
    for i in np.flatnonzero(partner < 0):
        if partner[i] >= 0:
            continue
        for j, first in neighbors[i]:
            old = partner[j]
            if old < 0:
                continue
            middle = pairs[old].sum() - j
            choices = [
                (end, k)
                for end, k in neighbors[middle]
                if end != i and partner[end] < 0
            ]
            if choices:
                end, last = choices[0]
                if scores[first] + scores[last] <= scores[old] + 1.15:
                    partner[i] = partner[j] = first
                    partner[middle] = partner[end] = last
                    break
    chosen = np.unique(partner[partner >= 0])
    return loops[chosen], faces[partner < 0], pairs[chosen]


def divide_triangles(points, faces):
    """각 변의 중점을 공유하며 면 중심을 연결한다. 열린 경계도 동일한 규칙으로 분할한다."""
    edges = np.stack([faces, np.roll(faces, -1, axis=1)], axis=2)
    unique, inverse = np.unique(
        np.sort(edges.reshape(-1, 2), axis=1), axis=0, return_inverse=True
    )
    mid = inverse.reshape(faces.shape) + len(points)
    centers = np.arange(len(faces)) + len(points) + len(unique)
    output = np.vstack([points, points[unique].mean(1), points[faces].mean(1)])
    loops = np.stack(
        [
            faces,
            mid,
            np.broadcast_to(centers[:, None], faces.shape),
            np.roll(mid, 1, axis=1),
        ],
        axis=2,
    )
    return output, loops.reshape(-1, 4)


def quad_mesh(points, faces, edit, protected=()):
    mode = edit.get("mode", PAIR_MODE)
    if mode == PAIR_MODE:
        angle = float(edit.get("maxAngle", 25))
        if not 0 <= angle <= 60:
            raise ValueError("허용 법선 각도는 0~60도입니다.")
        loops, remaining, pairs = pair_triangles(points, faces, angle, protected)
        if not len(loops):
            raise ValueError("조건에 맞는 사각형이 없습니다.")
        # 원래 대각선과 면 순서는 그대로 두고 원본 사각형의 정점과 대응 면을 보관한다.
        data = {"mode": mode, "quads": loops.tolist(), "trianglePairs": pairs.tolist()}
    elif mode == FULL_MODE:
        points, loops = divide_triangles(points, faces)
        faces = loops[:, [0, 1, 2, 0, 2, 3]].reshape(-1, 3)
        remaining = []
        data = {"mode": mode, "quads": loops.tolist()}
    else:
        raise ValueError("사각형 생성 방식을 확인하세요.")
    report = {
        "mode": mode,
        "quads": len(loops),
        "remaining": len(remaining),
        "coverage": 2 * len(loops) / len(faces),
    }
    return points, faces, data, report
