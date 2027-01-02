"""같은 위상의 작업 검수본에서 부위별 이동과 인접 면의 꺾임을 비교한다."""

import numpy as np

from . import geometry, surface, work_review

PROJECT = "project"
BEFORE = "beforeReview"
AFTER = "afterReview"
PART = "part"
BOUNDS = "bounds"
HASH = "sha256"
FIELDS = {PROJECT, BEFORE, AFTER, PART, BOUNDS}


def _read(root, entries, key, part):
    if not isinstance(key, str) or key not in entries:
        raise ValueError("등록된 작업 검수 ID를 지정하세요.")
    item = entries[key]
    data = work_review.read_asset(root, item, work_review.MODEL)
    model = geometry.parse_binary_model(data, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, part)
    return points, faces, item[work_review.MODEL][HASH]


def _pairs(faces):
    edges = np.sort(np.stack([faces, np.roll(faces, -1, axis=1)], axis=2).reshape(-1, 2), axis=1)
    order = np.lexsort((edges[:, 1], edges[:, 0]))
    same = np.all(edges[order[1:]] == edges[order[:-1]], axis=1)
    if np.any(same[:-1] & same[1:]):
        raise ValueError("세 면 이상이 만나는 모서리를 먼저 정리하세요.")
    indices = np.flatnonzero(same)
    return edges[order[indices]], order[indices] // 3, order[indices + 1] // 3


def _face_geometry(points, faces):
    triangles = points[faces]
    normals = np.cross(triangles[:, 1] - triangles[:, 0], triangles[:, 2] - triangles[:, 0])
    length = np.linalg.norm(normals, axis=1)
    if not np.all(np.isfinite(length) & (length > 0)):
        raise ValueError("퇴화한 면을 먼저 정리하세요.")
    normals /= length[:, None]
    return normals, length


def _angles(normals, left, right):
    cosine = np.einsum("ij,ij->i", normals[left], normals[right])
    return np.degrees(np.arccos(np.clip(cosine, -1, 1)))


def compare(before, after, faces, bounds=None):
    """기준 위치에서 양 끝점이 모두 범위 안인 내부 변만 같은 번호로 대조한다."""
    selected = np.ones(len(before), dtype=bool)
    if bounds is not None:
        low, high = geometry.checked_numeric_array(bounds, (2, 3))
        if np.any(low > high):
            raise ValueError("범위의 최솟값과 최댓값을 확인하세요.")
        selected = np.all((before >= low) & (before <= high), axis=1)
    edges, left, right = _pairs(faces)
    keep = selected[edges].all(axis=1)
    if not keep.any():
        raise ValueError("비교할 내부 모서리가 없습니다.")
    left, right = left[keep], right[keep]
    original, original_area2 = _face_geometry(before, faces)
    candidate, candidate_area2 = _face_geometry(after, faces)
    first = _angles(original, left, right)
    last = _angles(candidate, left, right)
    # 범위 경계에서 한쪽 면만 누락되지 않도록 검사한 변에 붙은 두 면을 모두 포함한다.
    face_ids = np.unique(np.concatenate((left, right)))
    ratios = candidate_area2[face_ids] / original_area2[face_ids]
    smallest = int(np.argmin(ratios))
    alignment = np.einsum("ij,ij->i", original[face_ids], candidate[face_ids])
    delta = after[selected] - before[selected]
    worst = int(np.argmax(last - first))
    return dict(
        vertices=int(selected.sum()),
        interiorEdges=len(first),
        adjacentFaces=len(face_ids),
        minAreaRatio=float(ratios[smallest]),
        minAreaFace=int(face_ids[smallest]),
        areaRatioP01=float(np.percentile(ratios, 1)),
        maxAreaRatio=float(ratios.max()),
        opposedNormals=int(np.count_nonzero(alignment < 0)),
        maxAbsXYZ=np.abs(delta).max(axis=0).tolist(),
        beforeP95Deg=float(np.percentile(first, 95)),
        afterP95Deg=float(np.percentile(last, 95)),
        maxIncreaseDeg=float(max(0, last[worst] - first[worst])),
        increasedEdge=edges[keep][worst].tolist() if last[worst] > first[worst] else None,
    )


def run(root, payload):
    if set(payload) - FIELDS:
        raise ValueError("지원하지 않는 검수 입력입니다.")
    entries = work_review.entries(root)
    part = payload.get(PART, 0)
    before, faces, source = _read(root, entries, payload.get(BEFORE), part)
    after, other, target = _read(root, entries, payload.get(AFTER), part)
    if before.shape != after.shape or not np.array_equal(faces, other):
        raise ValueError("같은 정점 순서와 면 인덱스를 가진 검수본이 필요합니다.")
    return dict(beforeHash=source, afterHash=target, **compare(before, after, faces, payload.get(BOUNDS)))
