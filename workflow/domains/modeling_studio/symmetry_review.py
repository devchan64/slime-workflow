"""가람 중립 바인드 메시의 X=0 대칭을 검사한다. 무기와 소켓은 제외한다."""
import numpy as np
from scipy.spatial import cKDTree

from . import geometry

FIELD = "symmetry"
LEFT, RIGHT = "Left", "Right"
LEFT_SUFFIX, RIGHT_SUFFIX = "_L", "_R"
MIRROR = np.array([-1., 1., 1.])
MM = 1000
POSITION_TOLERANCE = .001
WEIGHT_TOLERANCE = 1e-6
NORMAL_LIMIT_DEGREES = .01  # float32의 작은 삼각형 법선 누적 오차 허용
BATCH = 512


def counterpart(name):
    for first, second in ((LEFT, RIGHT), (RIGHT, LEFT)):
        if name.startswith(first):
            return second + name[len(first):]
    for first, second in ((LEFT_SUFFIX, RIGHT_SUFFIX), (RIGHT_SUFFIX, LEFT_SUFFIX)):
        if name.endswith(first):
            return name[:-len(first)] + second
    return name


def dot(a, b):
    return np.einsum("ij,ij->i", a, b)


def triangle_distances(samples, triangles):
    """투영점이 삼각형 내부에 있으면 평면 거리, 그 외에는 가장 가까운 변까지의 거리다."""
    a, b, c = triangles.transpose(1, 0, 2)
    normal = np.cross(b-a, c-a)
    square = dot(normal, normal)
    inside = square > 0
    nearest = np.full(len(a), np.inf)
    for start, end in ((a, b), (b, c), (c, a)):
        edge, offset = end-start, samples-start
        inside &= dot(np.cross(edge, offset), normal) >= 0
        scale = np.clip(dot(offset, edge) / np.maximum(dot(edge, edge), 1e-30), 0, 1)
        delta = offset - edge * scale[:, None]
        nearest = np.minimum(nearest, dot(delta, delta))
    nearest[inside] = dot(samples-a, normal)[inside]**2 / square[inside]
    return np.sqrt(nearest)


def reflection_errors(points, faces):
    """삼각형 반경과 최근접 정점 거리의 합 이내에 있는 모든 후보를 검사한다."""
    samples = points * MIRROR
    distances, partners = cKDTree(points).query(samples)
    pending = np.flatnonzero(distances > 0)
    if not len(pending):
        return distances, partners
    triangles = points[faces]
    centers = triangles.mean(axis=1)
    radii = np.linalg.norm(triangles-centers[:, None], axis=2).max(axis=1)
    buckets = np.ceil(np.log2(np.maximum(radii, 1)))
    for level in np.unique(buckets):
        group = np.flatnonzero(buckets == level)
        tree = cKDTree(centers[group])
        radius = radii[group].max()
        for start in range(0, len(pending), BATCH):
            ids = pending[start:start+BATCH]
            candidates = tree.query_ball_point(samples[ids], distances[ids]+radius)
            lengths = [len(row) for row in candidates]
            if not sum(lengths):
                continue
            selected = np.repeat(ids, lengths)
            surfaces = triangles[group[np.concatenate(candidates).astype(int)]]
            np.minimum.at(distances, selected, triangle_distances(samples[selected], surfaces))
    return distances, partners


def region_scores(points, errors):
    x, y, z = points.T
    arms = (abs(x) >= 210) & (y >= 640)
    regions = dict(head=y >= 1450, nape=(y >= 1435) & (y <= 1490) & (z < 0),
                   torso=(y >= 740) & (y < 1450) & ~arms, arms=arms, legs=(y < 740) & ~arms)
    return {name: dict(samples=int(mask.sum()), meanMm=float(errors[mask].mean()),
                       maxMm=float(errors[mask].max())) for name, mask in regions.items() if mask.any()}


def inspect(model):
    node, part, positions, faces = next(iter(model.collect_mesh_parts()))
    if "skin" not in model.nodes[node]:
        return dict(unavailable="스킨 없음")
    bones = model.document["skins"][model.nodes[node]["skin"]]["joints"]
    names = [model.nodes[j]["name"] for j in bones]
    if any(counterpart(name) not in names for name in names):
        return dict(unavailable="반대쪽 본 누락")
    swap = np.array([names.index(counterpart(name)) for name in names])
    bind = model.calculate_world_transforms()[bones, :3, 3] * MM
    bone_error = np.linalg.norm(bind*MIRROR-bind[swap], axis=1)
    points, ids = np.unique(positions.astype(float)*MM, axis=0, return_inverse=True)
    ids = ids.ravel()
    errors, partners = reflection_errors(points, ids[faces])
    matched = np.linalg.norm(points*MIRROR-points[partners], axis=1) <= POSITION_TOLERANCE
    edges = np.sort(np.vstack([ids[faces[:, [i, i-1]]] for i in range(3)]), axis=1)
    seam = edges[(points[edges, 0] == 0).all(axis=1)]
    counts = np.unique(seam, axis=0, return_counts=True)[1]
    report = dict(regions=region_scores(points, errors), maxBoneMm=float(bone_error.max()),
                  bones=len(bones), unmatched=int((~matched).sum()), seamEdges=len(counts),
                  seamErrors=int(np.count_nonzero(counts != 2)), weightError=None, passed=False)
    if not matched.all():
        return report
    attrs = part["attributes"]
    joints = model.read_accessor_values(attrs[geometry.VERTEX_JOINT_FIELD])
    weights = model.read_accessor_values(attrs[geometry.VERTEX_WEIGHT_FIELD])
    dense = np.zeros((len(ids), len(bones)))
    np.add.at(dense, (np.arange(len(ids))[:, None], joints), weights)
    # 동일 위치의 UV 분할 정점도 모두 반대쪽 가중치와 대조한다.
    first = np.unique(ids, return_index=True)[1]
    delta = abs(dense - dense[first[partners[ids]]][:, swap])
    # 같은 정점 집합을 서로 다른 대각선으로 연결하거나 감김 순서를 틀린 경우도 검출한다.
    def ordered(tris):
        indices = (tris.argmin(axis=1)[:, None] + np.arange(3)) % 3
        oriented = np.take_along_axis(tris, indices, axis=1)
        return oriented[np.lexsort(oriented.T)]

    original = ids[faces]
    mirrored = partners[original[:, ::-1]]
    report["facesMirrored"] = bool(np.array_equal(ordered(original), ordered(mirrored)))
    normals = model.read_accessor_values(attrs[geometry.VERTEX_NORMAL_FIELD])
    opposite = normals[first[partners[ids]]]
    report["normalError"] = float(np.linalg.norm(normals * MIRROR - opposite, axis=1).max())
    report["normalDegrees"] = float(np.degrees(2 * np.arcsin(min(1, report["normalError"] / 2))))
    report["weightError"] = float(delta.max())
    report["passed"] = bool(len(counts) and (counts == 2).all() and
                            bone_error.max() <= POSITION_TOLERANCE and delta.max() <= WEIGHT_TOLERANCE and
                            report["facesMirrored"] and report["normalDegrees"] <= NORMAL_LIMIT_DEGREES)
    return report
