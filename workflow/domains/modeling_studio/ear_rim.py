"""열린 절개선의 정점만 이동한다. 면 추가와 절개 구멍 채우기는 하지 않는다."""

import numpy as np

from . import lip_profile, surface

ITERATIONS = 16
BACKTRACKS = 16


def relax(points, faces, *, table=None):
    """경계의 짧은 변을 완화하며 인접 면의 방향과 면적을 검사한다."""
    edges, counts, _ = surface.edge_table(faces) if table is None else table
    boundary = edges[counts == 1]
    ids, indices, degree = np.unique(boundary, return_inverse=True, return_counts=True)
    if not len(ids) or np.any(degree != 2):
        raise ValueError("닫힌 절개선이 필요합니다.")
    pairs = indices.reshape(-1, 2)
    directed = np.vstack([pairs, pairs[:, ::-1]])
    neighbors = directed[np.argsort(directed[:, 0]), 1].reshape(-1, 2)
    affected = faces[np.isin(faces, ids).any(1)]
    vertices, local = np.unique(affected, return_inverse=True)
    local = local.reshape(-1, 3)
    rim = np.searchsorted(vertices, ids)
    current = points[vertices] * 1000

    def vectors(values):
        a, b, c = values[local].transpose(1, 0, 2)
        return np.cross(b - a, c - a)

    original = vectors(current)
    squared = np.sum(original * original, axis=1)
    for _ in range(ITERATIONS):
        delta = 0.4 * (current[rim][neighbors].mean(1) - current[rim])
        for _ in range(BACKTRACKS):
            candidate = current.copy()
            candidate[rim] += delta
            normals = vectors(candidate)
            bad = (np.sum(normals * original, axis=1) < 0.35 * squared) | (
                np.sum(normals * normals, axis=1) > 12 * squared
            )
            if not bad.any():
                break
            delta[np.isin(rim, local[bad])] *= 0.5
        if bad.any():
            break
        current = candidate
    result = points.copy()
    result[ids] = (current[rim] / 1000).astype(np.float32)
    lip_profile.deformation_report(points, result, faces)
    return result
