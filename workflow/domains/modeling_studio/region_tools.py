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
STROKE = "pathHeight"
HEIGHTS = "heights"
FEATHER = "featherSteps"
RADII = "radii"
OPERATIONS = (ARAP, BLEND, STROKE)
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


def _prepare_system(points, data, ids, radius):
    """고정된 원본과 제어점 순서, 표면 반경에만 유효한 선형계를 만든다."""
    edges, lengths = data[3:5]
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
    return local, i, j, unknown, fixed, lap, solve, rest


def _stroke_field(points, data, controls, widths):
    """경로의 누적 길이와 각 정점에서 가장 가까운 경로점을 원본별로 계산한다."""
    mesh = graph(points, *data[3:5])
    path = np.asarray(feature_curve(mesh, controls))
    if len(np.unique(path)) != len(path):
        raise ValueError("되돌아가거나 교차하는 경로는 나눠서 지정하세요.")
    arc = np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(points[path], axis=0), axis=1))]
    if np.any(np.diff(arc) <= 0):
        raise ValueError("길이가 0인 경로 구간입니다.")
    knots = arc[np.flatnonzero(np.isin(path, controls))]
    distance, _, nearest = dijkstra(
        mesh,
        indices=path,
        directed=False,
        min_only=True,
        return_predecessors=True,
        limit=max(widths),
    )
    ids = np.flatnonzero(np.isfinite(distance))
    if len(ids) > MAX_FREE:
        raise ValueError("패스 영향 범위를 줄이세요.")
    along = np.zeros(len(points))
    along[path] = arc
    position = along[nearest[ids]]
    width = np.interp(position, knots, widths)
    t = np.minimum(1, distance[ids] / width)
    weight = (1 - t) ** 2 * (1 + 2 * t)
    # 최단 경로의 계단 자국을 줄이되 경로 높이와 바깥 경계는 고정한다.
    local = mesh[ids][:, ids]
    local.data.fill(1.0)
    local = local + local.T
    degree = np.maximum(1, local.sum(axis=1).A1)
    return ids, position, knots, weight, local, degree, t


def _profile(values, count, limit, positive=False):
    profile = np.asarray(values)
    if (
        profile.shape != (count,)
        or profile.dtype.kind not in "iuf"
        or not np.isfinite(profile).all()
        or np.any(np.abs(profile.astype(float)) > limit)
        or (positive and np.any(profile <= 0))
    ):
        raise ValueError("제어점별 높이와 양의 반경을 미터 단위로 확인하세요.")
    return profile.astype(float)


class DeformationBatch:
    """불변 원본 하나에 대해서만 직전 선형계를 재사용하고 후보 위치는 보관하지 않는다."""

    def __init__(self, points, data):
        self.points = points
        self.data = data
        self.key = None
        self.system = None
        self.preparations = 0

    def stroke(self, edit):
        """원본 법선 방향의 절대 변위로 매번 다시 계산한다."""
        controls = indices(edit[CURVE], len(self.points))
        heights = _profile(edit[HEIGHTS], len(controls), MAX_MOVE)
        widths = _profile(edit[RADII], len(controls), 0.5, positive=True)
        key = (STROKE, tuple(controls), tuple(widths))
        if self.key != key:
            self.system = _stroke_field(self.points, self.data, controls, widths)
            self.key = key
            self.preparations += 1
        ids, position, knots, weight, local, degree, t = self.system
        offset = np.interp(position, knots, heights) * weight
        free = (t > 0) & (t < 1)
        for _ in range(3):
            average = (local @ offset) / degree
            offset[free] = (average[free] + offset[free]) * 0.5
        result = self.points.copy()
        steps = edit.get(FEATHER, 0)
        if type(steps) is not int or not 0 <= steps <= 128:
            raise ValueError("패스 변위 평활 횟수는 0~128 정수로 지정하세요.")
        displacement = self.data[2][ids] * offset[:, None]
        if steps:
            # 제어점도 함께 완화한다. 반경 밖과 높이 0인 끝 구간은 움직이지 않는다.
            active = offset != 0
            taper = np.minimum(1.0, weight * 10)[:, None]
            for _ in range(steps):
                mean = (local @ displacement) / degree[:, None]
                displacement[active] = ((mean + displacement) * 0.5 * taper)[active]
        result[ids] += displacement
        return result

    def deform(self, edit):
        if edit["operation"] == STROKE:
            return self.stroke(edit)
        points = self.points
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
        radius = float(edit["radius"])
        key = (tuple(ids), radius)
        if key != self.key:
            self.system = _prepare_system(points, self.data, ids, radius)
            self.key = key
            self.preparations += 1
        return _solve(points, self.system, goals, rounds, edit["operation"])


def deform(points, data, edit):
    return DeformationBatch(points, data).deform(edit)


def _solve(points, system, goals, rounds, operation):
    local, i, j, unknown, fixed, lap, solve, rest = system
    current = rest.copy()
    current[fixed] = goals
    current[unknown] += solve(-lap[:, fixed] @ (goals - rest[fixed]))
    if operation == ARAP:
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
