"""턱 아래 오목한 연결부와 목 절단면의 접힌 삼각형을 다듬는다."""

from hashlib import sha256

import numpy as np
from scipy.spatial import cKDTree
from threadpoolctl import threadpool_limits

from scripts.head_ear_posterior import MIRROR, guard_spacing
from scripts.head_helix_roll import diffuse, fit, helix
from scripts.head_neck_fair import constrained_step

SOURCE_HASH = "61cc6b933caae29817e7725e9ead2e6a87a42386e10079be1355c66f51e2ff59"


def influence(points):
    x, y, z = points.T * 1000
    s = fit.smooth
    throat = (
        s((y - 722) / 9)
        * s((751 - y) / 10)
        * s((38 - abs(x)) / 12)
        * s((z - 12) / 12)
        * s((61 - z) / 12)
    )
    base = 0.12 * s((721 - y) / 9)
    return np.maximum(throat, base)


def unfold(points, faces, pair):
    """턱 아래에서 XZ 투영 면적의 부호가 바뀐 삼각형을 아래 방향으로 복원한다."""
    x, y, z = points.T * 1000
    s = fit.smooth
    weights = (
        s((20 - abs(x)) / 8)
        * s((y - 729) / 4)
        * s((742 - y) / 5)
        * s((z - 27) / 7)
        * s((49 - z) / 7)
    )
    active = np.flatnonzero(weights > 0)
    local = faces[(weights[faces] > 0).any(1)]
    from scipy.optimize import minimize

    uv = points[:, [0, 2]] * 1000

    def energy(delta):
        q = uv.copy()
        q[active] += delta.reshape(-1, 2)
        a, b, c = q[local].transpose(1, 0, 2)
        u, v = b - a, c - a
        area = u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0]
        loss = np.minimum(area - 0.25, 0)
        grad = np.zeros_like(q)
        for j, d in enumerate((b - c, c - a, a - b)):
            np.add.at(
                grad, local[:, j], loss[:, None] * np.column_stack((d[:, 1], -d[:, 0]))
            )
        return 0.5 * (loss @ loss + 0.001 * (delta @ delta)), grad[
            active
        ].ravel() + 0.001 * delta

    solution = minimize(
        energy,
        np.zeros(len(active) * 2),
        method="L-BFGS-B",
        jac=True,
        options={"maxiter": 500},
    )
    result = points.copy()
    result[np.ix_(active, [0, 2])] += solution.x.reshape(-1, 2) * 0.001
    result = (result + result[pair] * MIRROR) / 2
    a, b, c = result[local].transpose(1, 0, 2)
    if np.any(np.cross(b - a, c - a)[:, 1] >= 0):
        raise ValueError("턱밑 단면의 접힘이 남았습니다.")
    return result


def build(data, radius_mm):
    if sha256(data).hexdigest() != SOURCE_HASH or not 0 < radius_mm <= 2:
        raise ValueError("r27.253 두상과 0 초과 2 mm 이하의 평활 반경을 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    pair = cKDTree(points).query(points * MIRROR)[1]
    with threadpool_limits(limits=1, user_api="blas"):
        points = unfold(points, faces, pair)
    weight = influence(points)
    with threadpool_limits(limits=1, user_api="blas"):
        target = diffuse(points, faces, weight, radius_mm**2 / 8)
        result = guard_spacing(points, target, faces)
    result[:, 1] = np.maximum(result[:, 1], points[:, 1] - 0.00035)
    result = (result + result[pair] * MIRROR) / 2
    result = constrained_step(points, result - points, faces, pair)
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)


def compare(before, after):
    """원본의 동일 면 집합을 사용해 두 부위의 국소 꺾임을 비교한다."""
    from scripts.head_ear_surface_review import angles

    _, part, _ = helix.prepare(before, 0)
    _, edited, _ = helix.prepare(after, 0)
    points, faces = part[2:4]
    if not np.array_equal(faces, edited[3]):
        raise ValueError("같은 연결 구조의 두상만 비교하세요.")
    _, y, z = points[faces].mean(1).T * 1000

    def measure(vertices):
        return {
            "base": angles(vertices, faces[y < 716]),
            "throat": angles(vertices, faces[(y > 730) & (y <= 745) & (z < 65)]),
        }

    return {"before": measure(points), "after": measure(edited[2])}
