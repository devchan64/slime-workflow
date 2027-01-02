"""중립 형상과 입술 접촉선을 유지하고 개방 시 인접 면의 꺾임을 줄인다."""

import numpy as np
from scipy.sparse import coo_matrix, eye
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from . import replay_mouth as mouth

OPEN_ANGLES = (6, 12)


def adjacent_faces(faces):
    edges = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    order = np.lexsort(edges.T)
    shared = np.flatnonzero((edges[order[1:]] == edges[order[:-1]]).all(axis=1))
    return order[shared] // 3, order[shared + 1] // 3


def normal_changes(points, faces, weights, angle):
    """정점마다 하악 영향이 한 단위 변할 때의 단위 면 법선 미분을 계산한다."""
    rotation = Rotation.from_euler("x", angle, degrees=True).as_matrix()
    shift = (points - mouth.PIVOT) @ (rotation - np.eye(3)).T
    posed = (points + weights[:, None] * shift)[faces] * 1000
    edges = np.roll(posed, -1, axis=1) - posed
    cross = np.cross(edges[:, 0], edges[:, 1])
    area = np.linalg.norm(cross, axis=1)
    if np.any(area < 1e-5):
        raise ValueError("입술에 면적이 너무 작은 삼각형이 있습니다.")
    normals = cross / area[:, None]
    gradient = (
        np.cross(cross[:, None, :], np.roll(edges, -1, axis=1))
        / area[:, None, None] ** 2
    )
    displacement = (normals[:, None, :] * shift[faces] * 1000).sum(axis=2)
    return normals, -gradient * displacement[:, :, None]


def fit(points, faces, weights, lip_rows, penalty):
    """미터 단위의 대칭 입술에서 마지막 접촉 고리와 주변 피부를 고정한다. 개폐 교차는 별도 검수한다."""
    if (
        not np.isfinite(penalty)
        or penalty <= 0
        or lip_rows.ndim != 2
        or len(lip_rows) < 2
    ):
        raise ValueError("양수인 웨이트 보존 강도와 입술 고리 배열을 지정하세요.")
    if (
        lip_rows.size == 0
        or lip_rows.min() < 0
        or lip_rows.max() >= len(points)
        or len(np.unique(lip_rows)) != lip_rows.size
    ):
        raise ValueError("입술 고리 정점 번호를 확인하세요.")
    ids = lip_rows[:-1].ravel()
    distance, mirror = cKDTree(points[ids]).query(points[ids] * [-1, 1, 1])
    if distance.max() > 1e-7 or not np.array_equal(mirror[mirror], np.arange(len(ids))):
        raise ValueError("좌우 대칭인 입술 고리가 필요합니다.")
    region = np.zeros(len(points), bool)
    region[ids] = True
    local = faces[region[faces].any(axis=1)]
    i, j = adjacent_faces(local)
    columns = np.hstack([local[i], local[j]])
    lhs = eye(len(ids)) * penalty
    rhs = np.zeros(len(ids))
    for angle in OPEN_ANGLES:
        normals, change = normal_changes(points, local, weights, angle)
        coefficients = np.concatenate([change[i], -change[j]], axis=1).transpose(
            0, 2, 1
        )
        # 공유 정점은 희소 행렬로 변환할 때 양쪽 미분이 합산된다.
        matrix = coo_matrix(
            (
                coefficients.ravel(),
                (
                    np.repeat(np.arange(3 * len(i)), 6),
                    np.repeat(columns, 3, axis=0).ravel(),
                ),
            ),
            shape=(3 * len(i), len(points)),
        ).tocsr()[:, ids]
        lhs = lhs + matrix.T @ matrix
        rhs -= matrix.T @ (normals[i] - normals[j]).ravel()
    correction = spsolve(lhs, rhs)
    result = weights.astype(float)
    result[ids] += correction * mouth.smooth((abs(points[ids, 0]) * 1000 - 8) / 6)
    result[ids] = (result[ids] + result[ids[mirror]]) / 2
    if not np.isfinite(result).all() or result.min() < 0 or result.max() > 1:
        raise ValueError("하악 웨이트가 허용 범위를 벗어났습니다.")
    return result
