"""바인드 자세의 대칭 및 절제 예상 경계만 읽는다. 면이나 웨이트는 변경하지 않는다."""
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.spatial import cKDTree

SYMMETRY = "symmetryReview"
PATCH = "patchReview"


def oriented_keys(faces):
    # 시작 정점만 통일한다. 뒤집힌 면은 다른 키로 남겨 둔다.
    columns = (faces.argmin(axis=1)[:, None] + np.arange(3)) % 3
    return np.take_along_axis(faces, columns, axis=1)


def diagonal_changes(points, faces, reflected):
    """같은 네 정점을 반대 대각선으로 나눈 경우 두 대각선 중점의 거리를 기록한다."""
    keys = set(map(tuple, oriented_keys(faces)))
    missing = [tuple(face) for face in reflected if tuple(face) not in keys]
    if not missing:
        return dict(reversedFaces=0, missingReflectedFaces=0, diagonalFaces=0, otherFaces=0, maxMidpointGapMm=0.0)
    reversed_count = sum((a, c, b) in keys for a, b, c in missing)
    opposite = {}
    for a, b, c in reflected:
        opposite[a, b] = c
        opposite[b, c] = a
        opposite[c, a] = b

    def present(a, b, c):
        return (a, b, c) in keys or (b, c, a) in keys or (c, a, b) in keys

    changes = []
    for a, b, c in missing:
        for u, v, w in ((a, b, c), (b, c, a), (c, a, b)):
            d = opposite.get((v, u))
            if d is not None and present(u, d, w) and present(v, w, d):
                changes.append((u, v, w, d))
                break
    gap = 0.0
    if changes:
        u, v, w, d = points[np.asarray(changes)].transpose(1, 0, 2)
        gap = float(np.linalg.norm((u + v - w - d) / 2, axis=1).max() * 1000)
    return dict(reversedFaces=reversed_count, missingReflectedFaces=len(missing), diagonalFaces=len(changes),
                otherFaces=len(missing) - len(changes), maxMidpointGapMm=gap)


def symmetry(points, faces, reflection, tolerance):
    """좌표 대칭과 반사 후 삼각형의 연결·감김 방향 일치를 분리한다."""
    distance, pairs = cKDTree(points).query(points * reflection, k=2)
    target = pairs[:, 0]
    matched = (distance[:, 0] <= tolerance) & (distance[:, 1] > tolerance)
    matched &= (target[target] == np.arange(len(points))) & matched[target]
    valid = matched[faces].all(axis=1)
    reflected = oriented_keys(target[faces[valid, ::-1]])
    changes = diagonal_changes(points, faces, reflected)
    middle = np.abs(points[:, 0]) <= tolerance
    crosses = (points[faces, 0].min(axis=1) < -tolerance) & (points[faces, 0].max(axis=1) > tolerance)
    return dict(
        tolerance=tolerance, centerVertices=int(middle.sum()), crossingFaces=int(crosses.sum()),
        unmatchedVertices=int((~matched).sum()), uncheckedFaces=int((~valid).sum()),
        **changes, examples=np.flatnonzero(~matched)[:8].tolist(),
    )


def patch_boundary(points, faces, spec, *, part_index=None):
    """인접 면 중심을 따라 반경 내를 탐색해 얇은 귀 반대편으로 선택이 튀지 않게 한다."""
    center = np.asarray(spec["center"], dtype=float)
    radius = float(spec["radius"])
    if center.shape != (3,) or not np.isfinite(center).all() or not np.isfinite(radius) or radius <= 0:
        raise ValueError("절제 검토 중심과 양수 반경을 확인하세요.")
    centers = points[faces].mean(axis=1)
    distance, seed = cKDTree(centers).query(center)
    if distance > radius:
        raise ValueError("중심에 가까운 삼각형이 없습니다.")
    directed = faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2)
    edges, inverse, counts = np.unique(
        np.sort(directed, axis=1), axis=0, return_inverse=True, return_counts=True
    )
    inverse = inverse.ravel()
    order = np.argsort(inverse)
    starts = (np.cumsum(counts) - counts)[counts == 2]
    first, second = order[starts] // 3, order[starts + 1] // 3
    lengths = np.linalg.norm(centers[first] - centers[second], axis=1)
    graph = csr_matrix((lengths, (first, second)), shape=(len(faces), len(faces)))
    selected = np.isfinite(dijkstra(graph, directed=False, indices=seed, limit=radius))
    included = np.bincount(inverse, weights=np.repeat(selected, 3), minlength=len(edges))
    rim = edges[(included == 1) & (counts == 2)]
    touched = np.unique(faces[selected])
    problematic = np.unique(edges[counts != 2])
    protected = np.intersect1d(touched, problematic)
    euler = len(touched) - int((included > 0).sum()) + int(selected.sum())
    loops = 0
    if len(rim):
        vertices, indices, degree = np.unique(rim, return_inverse=True, return_counts=True)
        if np.all(degree == 2):
            adjacency = csr_matrix((np.ones(len(rim)), tuple(indices.reshape(-1, 2).T)),
                                   shape=(len(vertices), len(vertices)))
            loops = int(connected_components(adjacency, directed=False, return_labels=False))
    report = dict(
        seedFace=int(seed), selectedFaces=int(selected.sum()), boundaryEdges=len(rim),
        closedLoops=loops, protectedVertices=len(protected), euler=euler,
        diskCandidate=loops == 1 and not len(protected) and euler == 1,
    )
    from . import patch_rebuild

    if spec.get(patch_rebuild.DRAFT) is True:
        if not report["diskCandidate"] or part_index is None:
            raise ValueError("보호 경계와 분리된 원판만 초안을 생성할 수 있습니다.")
        report[patch_rebuild.DRAFT] = patch_rebuild.refined_draft(faces, np.flatnonzero(selected), part_index)
    return report


ALIGN = "alignMirrorFaces"


def align_faces(points, faces, reflection, tolerance, source_sign):
    """단일 메시의 대응점이 유일할 때만 기준 쪽 삼각형을 반사한다. 기존 경계와 정점 번호를 보존한다."""
    if type(source_sign) is not int or source_sign not in (-1, 1):
        raise ValueError("기준 반쪽은 +1 또는 -1입니다.")
    distances, nearest = cKDTree(points).query(points * reflection, k=2)
    pairs = nearest[:, 0]
    if (np.any(distances[:, 0] > tolerance) or np.any(distances[:, 1] <= tolerance)
            or not np.array_equal(pairs[pairs], np.arange(len(points)))):
        raise ValueError("좌우 정점이 일대일로 대응하지 않습니다.")
    x = points[faces, 0] * source_sign
    positive = x.max(axis=1) > tolerance
    negative = x.min(axis=1) < -tolerance
    if np.any(positive == negative) or positive.sum() != negative.sum():
        raise ValueError("중심선을 가로지르거나 양쪽 면 수가 다른 메시입니다.")
    old = faces[negative]
    new = pairs[faces[positive, ::-1]]
    changes = diagonal_changes(points, old, oriented_keys(new))
    if changes["otherFaces"] != changes["reversedFaces"]:
        raise ValueError("대각선과 감김 교정만으로 정합할 수 없는 면이 있습니다.")
    # 양쪽이 이미 일치하면 면 순서와 정점 속성을 그대로 둔다.
    if not changes["missingReflectedFaces"]:
        return faces, changes
    result = faces.copy()
    result[negative] = new
    return result, changes
