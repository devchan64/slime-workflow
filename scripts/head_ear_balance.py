"""r27.244에서 이륜 외측과 뒤쪽을 반대로 이동하고 급한 면 꺾임을 완화한다."""

from hashlib import sha256

import numpy as np
from scipy.optimize import minimize
from scipy.spatial import cKDTree

from scripts.head_ear_surface import MIRROR
from scripts.head_helix_roll import diffuse, fit, helix

SOURCE_HASH = "20c0f5ee1a4a3f63b6975851eb7d3a6c83256f9b992c8ebb23e8c26cf919b73d"
SOLVER = "L-BFGS-B"
MAX_STEPS = 150
FIDELITY = 0.025
NORMAL_COSINE = 0.985


def adjacent_faces(faces):
    edges = np.sort(np.stack([faces.ravel(), np.roll(faces, 1, 1).ravel()], axis=1))
    _, index, counts = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    if np.any(counts > 2):
        raise ValueError("비다양체 모서리는 지원하지 않습니다.")
    sequence = np.argsort(index.ravel()) // 3
    ends = np.cumsum(counts)[counts == 2]
    return sequence[ends - 1], sequence[ends - 2]


def altitude_scale(initial, faces):
    """가장 낮은 삼각형 높이에 비례해 정점별 탐색 보폭을 제한한다."""
    a, b, c = initial[faces].transpose(1, 0, 2)
    area = np.linalg.norm(np.cross(a - b, a - c), axis=1)
    if np.any(area <= 0):
        raise ValueError("면적이 없는 삼각형입니다.")
    scale = np.ones(len(initial))
    for j in range(3):
        edge = initial[faces[:, j - 1]] - initial[faces[:, j - 2]]
        np.minimum.at(scale, faces[:, j], area / np.linalg.norm(edge, axis=1))
    return scale


def relax(points, target, faces):
    """변형 영역과 한 겹의 이웃만 이동한다. 경계 양쪽의 법선은 고정된 이웃 면까지 포함한다."""
    ids = np.flatnonzero(np.linalg.norm(target - points, axis=1) > 1e-9)
    if not len(ids):
        return target.copy()
    local = faces[np.isin(faces, ids).any(1)]
    ids = np.unique(local)
    local = faces[np.isin(faces, ids).any(1)]
    local = faces[np.isin(faces, np.unique(local)).any(1)]
    keep, inverse = np.unique(local, return_inverse=True)
    local = inverse.reshape(local.shape)
    left, right = adjacent_faces(local)
    initial = target[keep] * 1000
    free = np.isin(keep, ids)
    scale = altitude_scale(initial, local)[free].repeat(3)

    def energy(parameters):
        delta = parameters * scale
        current = initial.copy()
        current[free] += delta.reshape(-1, 3)
        a, b, c = current[local].transpose(1, 0, 2)
        normal = np.cross(b - a, c - a)
        magnitude = np.linalg.norm(normal, axis=1)[:, None]
        if np.any(magnitude <= 0):
            raise ValueError("최적화 중 면이 퇴화했습니다.")
        normal /= magnitude
        dots = (normal[left] * normal[right]).sum(1)
        loss = np.maximum(NORMAL_COSINE - dots, 0)
        # 단위 법선의 미분을 각 면의 세 정점에 누적한다.
        dn = np.zeros_like(normal)
        np.add.at(dn, left, -loss[:, None] * normal[right])
        np.add.at(dn, right, -loss[:, None] * normal[left])
        dn = (dn - normal * (dn * normal).sum(1)[:, None]) / magnitude
        grad = np.zeros_like(current)
        np.add.at(grad, local[:, 0], np.cross(b - c, dn))
        np.add.at(grad, local[:, 1], np.cross(c - a, dn))
        np.add.at(grad, local[:, 2], np.cross(a - b, dn))
        return 0.5 * (loss @ loss + FIDELITY * (delta @ delta)), (
            grad[free].ravel() + FIDELITY * delta
        ) * scale

    solution = minimize(
        energy,
        np.zeros(3 * free.sum()),
        jac=True,
        method=SOLVER,
        options={"maxiter": MAX_STEPS},
    )
    if not np.isfinite(solution.fun) or (
        not solution.success and solution.nit < MAX_STEPS
    ):
        raise ValueError("귀 표면 최적화 실패")
    result = target.copy()
    result[keep[free]] += (solution.x * scale).reshape(-1, 3) * 0.001
    return result


def build(data, amount_mm):
    if sha256(data).hexdigest() != SOURCE_HASH or not 0 <= amount_mm <= 5:
        raise ValueError("r27.244 전체 원본과 0~5 mm 보정량을 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    x, y, z = points.T * 1000
    smooth = fit.smooth
    span = (
        smooth((abs(x) - 77) / 18)
        * smooth((y - 787) / 18)
        * smooth((848 - y) / 12)
        * smooth((-z - 12) / 14)
    )
    target = points.copy()
    target[:, 2] += amount_mm * 0.001 * span - 0.0045 * np.exp(
        -(((abs(x) - 81) / 6) ** 2)
    ) * smooth((-z - 28) / 10) * smooth((y - 794) / 14) * smooth((848 - y) / 9)
    weight = (
        smooth((abs(x) - 69) / 7)
        * smooth((-z - 19) / 13)
        * smooth((y - 785) / 13)
        * smooth((851 - y) / 10)
    )
    rounded = diffuse(target, faces, weight, 0.49)
    target[:, 2] = rounded[:, 2]
    target[:, :2] += (rounded[:, :2] - target[:, :2]) * smooth((91 - abs(x)) / 4)[
        :, None
    ]
    result = relax(points, target, faces)
    pair = cKDTree(points).query(points * MIRROR)[1]
    result = (result + result[pair] * MIRROR) / 2
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)
