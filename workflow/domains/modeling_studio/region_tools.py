"""메시 변을 따른 선택과 고정 경계 국소 변형. 좌표는 바인드 월드 m."""

import numpy as np
from scipy.sparse import csr_matrix, diags
from scipy.sparse.csgraph import dijkstra
from scipy.sparse.linalg import splu

MASK = "geodesicMask"
CURVE = "featureCurve"
PAIRS = "regionCorrespondence"
ARAP = "arapDeform"
BLEND = "boundaryBlend"
OPERATIONS = (ARAP, BLEND)
MAX_HANDLES = 512
MAX_FREE = 20000
MAX_MOVE = 0.05
MAX_ITERATIONS = 20


def indices(values, count):
    ids = np.asarray(values)
    if (
        ids.ndim != 1
        or not 0 < len(ids) <= MAX_HANDLES
        or ids.dtype.kind != "i"
        or ids.min() < 0
        or ids.max() >= count
        or len(np.unique(ids)) != len(ids)
    ):
        raise ValueError("중복 없는 유효한 정점 번호를 지정하세요.")
    return ids


def graph(points, edges, lengths):
    return csr_matrix((lengths, tuple(edges.T)), shape=(len(points),) * 2)


def distances(mesh, seeds, radius):
    if not np.isfinite(radius) or radius <= 0:
        raise ValueError("표면 반경을 확인하세요.")
    return dijkstra(mesh, indices=seeds, directed=False, min_only=True, limit=radius)


def feature_curve(mesh, controls):
    if not 2 <= len(controls) <= 32:
        raise ValueError("구조선은 제어점 2~32개가 필요합니다.")
    path = [int(controls[0])]
    for start, end in zip(controls, controls[1:]):
        dist, prev = dijkstra(
            mesh, indices=start, directed=False, return_predecessors=True
        )
        if not np.isfinite(dist[end]):
            raise ValueError("분리된 면 사이에 구조선을 만들 수 없습니다.")
        segment = []
        while end != start:
            segment.append(int(end))
            end = prev[end]
        path.extend(reversed(segment))
    return path


def inspect(points, data, request):
    mesh = graph(points, *data[3:5])
    result = {}
    if MASK in request:
        spec = request[MASK]
        d = distances(mesh, indices(spec["seeds"], len(points)), float(spec["radius"]))
        ids = np.flatnonzero(np.isfinite(d))
        result[MASK] = dict(indices=ids.tolist(), distances=d[ids].tolist())
    if CURVE in request:
        path = feature_curve(mesh, indices(request[CURVE], len(points)))
        result[CURVE] = dict(indices=path, positions=points[path].tolist())
    if PAIRS in request:
        ids = indices(request[PAIRS], len(points))
        result[PAIRS] = dict(indices=ids.tolist(), positions=points[ids].tolist())
    return result


def deform(points, data, edit):
    """대응점은 고정한다. 경계 블렌드는 변위를 조화 보간하고 ARAP는 국소 회전을 반복 추정한다."""
    handles = edit[PAIRS]
    ids = indices(handles["indices"], len(points))
    goals = np.asarray(handles["positions"], float)
    rounds = edit.get("iterations", 4)
    if (
        goals.shape != (len(ids), 3)
        or not np.isfinite(goals).all()
        or np.any(np.linalg.norm(goals - points[ids], axis=1) > MAX_MOVE)
        or type(rounds) is not int
        or not 1 <= rounds <= MAX_ITERATIONS
    ):
        raise ValueError("대응점의 위치와 반복 횟수를 확인하세요.")
    edges, lengths = data[3:5]
    radius = float(edit["radius"])
    d = distances(graph(points, edges, lengths), ids, radius)
    free = np.flatnonzero((d > 0) & (d < radius))
    if not 0 < len(free) <= MAX_FREE:
        raise ValueError("반경에 자유 정점 1~20000개가 필요합니다.")
    active = edges[(d[edges] < radius).any(axis=1)]
    local, inv = np.unique(active, return_inverse=True)
    i, j = inv.reshape(-1, 2).T
    unknown = np.searchsorted(local, free)
    fixed = np.searchsorted(local, ids)
    adj = csr_matrix((np.ones(len(i)), (i, j)), shape=(len(local),) * 2)
    adj = adj + adj.T
    lap = (diags(np.asarray(adj.sum(axis=1)).ravel()) - adj).tocsr()[unknown]
    solve = splu(lap[:, unknown].tocsc()).solve
    rest = points[local].astype(float)
    current = rest.copy()
    current[fixed] = goals
    current[unknown] += solve(-lap[:, fixed] @ (goals - rest[fixed]))
    if edit["operation"] == ARAP:
        original = rest[i] - rest[j]
        for _ in range(rounds):
            covariance = np.zeros((len(local), 3, 3))
            outer = (current[i] - current[j])[:, :, None] * original[:, None, :]
            for ends in (i, j):
                np.add.at(covariance, ends, outer)
            u, _, vt = np.linalg.svd(covariance)
            u[:, :, -1] *= np.sign(np.linalg.det(u @ vt))[:, None]
            rotations = u @ vt
            target = np.einsum(
                "nij,nj->ni", (rotations[i] + rotations[j]) * 0.5, original
            )
            rhs = np.zeros_like(current)
            np.add.at(rhs, i, target)
            np.add.at(rhs, j, -target)
            current[unknown] += solve(rhs[unknown] - lap @ current)
    if (
        not np.isfinite(current).all()
        or np.max(np.linalg.norm(current - rest, axis=1)) > MAX_MOVE
    ):
        raise ValueError("변형 범위를 초과했습니다.")
    result = points.copy()
    result[local] = current
    return result
