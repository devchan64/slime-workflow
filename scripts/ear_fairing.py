"""정점 목표와 원래 면적을 보존하면서 국소 패치의 과도한 법선 변화를 억제한다."""

import numpy as np
from scipy.optimize import minimize
from scripts.ear_fold_angles import shared_edges

SOLVER = "L-BFGS-B"
ITERATIONS = 180


def objective(points_mm, triangles, indices, target_mm, stiffness):
    """고정 경계 한 겹을 포함한 패치에서 이동 대상 정점만 최적화한다."""
    base = np.asarray(points_mm, float)
    tri = np.asarray(triangles)
    k = np.asarray(indices)
    target = np.asarray(target_mm, float)
    if (
        base.ndim != 2
        or base.shape[1] != 3
        or not np.isfinite(base).all()
        or tri.ndim != 2
        or tri.shape[1] != 3
        or not len(tri)
        or k.ndim != 1
        or not len(k)
        or len(np.unique(k)) != len(k)
        or any(
            a.dtype.kind not in "iu" or a.min() < 0 or a.max() >= len(base)
            for a in (tri, k)
        )
        or target.shape != (len(k), 3)
        or not np.isfinite(target).all()
        or not np.isfinite(stiffness)
        or stiffness < 0
    ):
        raise ValueError("패치 좌표·면·이동 대상과 굴곡 강도를 확인하세요.")
    _, pairs = shared_edges(tri)
    first, second, third = base[tri].transpose(1, 0, 2)
    original = np.cross(second - first, third - first)
    sq = (original * original).sum(1)
    if (sq <= 1e-20).any():
        raise ValueError("면적이 없는 삼각형이 포함되어 있습니다.")

    def loss(c):
        pts = base.copy()
        shift = c.reshape(-1, 3)
        pts[k] += shift
        a, b, d = pts[tri].transpose(1, 0, 2)
        ab = b - a
        ac = d - a
        raw = np.cross(ab, ac)
        length = np.maximum(np.linalg.norm(raw, axis=1, keepdims=True), 1e-12)
        n = raw / length
        delta = n[pairs[:, 0]] - n[pairs[:, 1]]
        mag = (delta * delta).sum(1)
        grad = stiffness * 4 * delta * (mag + 0.08)[:, None]
        dn = np.stack(
            [
                np.bincount(pairs[:, 0], g, minlength=len(n))
                - np.bincount(pairs[:, 1], g, minlength=len(n))
                for g in grad.T
            ],
            1,
        )
        dn = (dn - n * (dn * n).sum(1, keepdims=True)) / length
        collapse = np.minimum(0, (raw * original).sum(1) / sq - 0.60)
        expand = np.maximum(0, length.ravel() / np.sqrt(sq) - 1.65)
        dn += 250 * (
            collapse[:, None] * original / sq[:, None]
            + expand[:, None] * n / np.sqrt(sq[:, None])
        )
        db = np.cross(ac, dn)
        dd = np.cross(dn, ab)
        vg = np.stack([-db - dd, db, dd], 1).reshape(-1, 3)
        g = np.stack(
            [np.bincount(tri.ravel(), v, minlength=len(base)) for v in vg.T], 1
        )[k]
        deviation = shift - target
        return stiffness * mag @ (mag + 0.16) + 125 * (
            collapse @ collapse + expand @ expand
        ) + 0.5 * (deviation**2).sum(), (g + deviation).ravel()

    return loss


def solve(points_mm, triangles, indices, target_mm, bounds_mm, stiffness):
    """반복 한도에서 얻은 후보도 반환한다. 저장 전 반전·교차·가림 검사는 호출부가 수행한다."""
    loss = objective(points_mm, triangles, indices, target_mm, stiffness)
    bounds = np.asarray(bounds_mm, float)
    if (
        bounds.shape != (len(indices),)
        or not np.isfinite(bounds).all()
        or (bounds < 0).any()
    ):
        raise ValueError("각 정점의 축별 이동 한도를 확인하세요.")
    limits = bounds.repeat(3)
    result = minimize(
        loss,
        np.asarray(target_mm, float).ravel(),
        jac=True,
        bounds=list(zip(-limits, limits)),
        method=SOLVER,
        options={"maxiter": ITERATIONS},
    )
    if not np.isfinite(result.x).all() or not (
        result.success or result.nit >= ITERATIONS
    ):
        raise ValueError("굴곡 최적화가 정상적으로 끝나지 않았습니다.")
    return result.x.reshape(-1, 3)
