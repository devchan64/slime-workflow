"""분리 귀의 절개선과 안쪽을 고정하고 후면의 짧은 파장 굴곡만 줄인다."""

import numpy as np
from scipy.spatial import cKDTree

from scripts.ear_fairing import solve
from scripts.ear_fold_angles import shared_edges, summarize
from scripts.ear_rear_contours import PROFILE_BACK, PROFILE_Y, smooth
from scripts.stage_ear_placement import rim


def weights(points, faces):
    width, y, z = (points * 1000).T
    distance = cKDTree(rim(points, faces)).query(points)[0] * 1000
    return (
        smooth((distance - 1) / 5)
        * smooth((-z - 28) / 7)
        * smooth((abs(width) - 73) / 5)
        * smooth((y - 786) / 10)
        * smooth((851 - y) / 8)
    )


def fair(points, faces, stiffness, bound_mm):
    """면적 변화에 제약을 두고 굴곡을 완화한 뒤 r27.141 측면 후연을 복원한다."""
    weight = weights(points, faces)
    ids = np.flatnonzero(weight > 0.01)
    patch = faces[(weight[faces] > 0.01).any(1)]
    delta = solve(
        points * 1000,
        patch,
        ids,
        np.zeros((len(ids), 3)),
        bound_mm * weight[ids],
        stiffness,
    )
    result = points.copy()
    result[ids] += delta * 0.001
    _, y, z = points.T * 1000
    peak = np.interp(y, PROFILE_Y, PROFILE_BACK)
    posterior = (
        0.2
        * smooth((-z - 35) / 4)
        * smooth((835 - y) / 10)
        * smooth((z + peak + 5) / 4)
    )
    valley = 0.55 * smooth((peak + z - 1) / 3) * smooth((-z - 29) / 6)
    upper = 0.5 * np.exp(-(((y - 841.7) / 2.3) ** 2))
    result[:, 2] -= 0.001 * weight * (posterior - valley + upper)
    return result


def angles(points, faces, other):
    edges, pairs = shared_edges(faces)
    active = (weights(points, faces)[edges] > 0.5).all(1)
    return [summarize(p, faces, pairs[active], edges[active]) for p in (points, other)]
