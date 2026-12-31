"""고정된 다중 시점에서 국소 조형 계수를 탐색한다."""

import numpy as np
from scipy.optimize import linprog

STEP_LIMITS = (2, 1.5, 1, 0.75, 0.5)
LINE_SEARCH = (0, 0.25, 0.5, 0.75, 1)
COEFFICIENT_LIMIT = 6
VIEW_COUNT = 8


def fit_depth_weights(score, count):
    """score는 입력 계수에서 8개 고정 시점의 오차를 반환한다. 실제로 개선된 계수만 반환한다."""

    def measure(weights):
        values = np.asarray(score(weights), dtype=float)
        if values.shape != (VIEW_COUNT,) or not np.isfinite(values).all():
            raise ValueError("시점별 유한한 오차 8개가 필요합니다.")
        return values

    weights = np.zeros(count)
    start = measure(weights)
    current = np.zeros_like(start)
    accepted = weights.copy()
    best_loss = 0.0
    for step in STEP_LIMITS:
        # 오차의 선형 근사에서 평균과 최악의 증가량을 함께 줄인다.
        gradient = np.stack(
            [
                (measure(weights + axis) - measure(weights - axis)) / 2
                for axis in np.eye(count)
            ],
            axis=1,
        )
        bounds = [
            (max(-step, -COEFFICIENT_LIMIT - v), min(step, COEFFICIENT_LIMIT - v))
            for v in weights
        ]
        solution = linprog(
            np.r_[gradient.mean(0) * 1.3, 1],
            A_ub=np.c_[gradient, -np.ones(VIEW_COUNT)],
            b_ub=-current,
            bounds=[*bounds, (None, None)],
        )
        if not solution.success:
            raise RuntimeError(solution.message)
        tests = []
        for alpha in LINE_SEARCH:
            candidate = weights + alpha * solution.x[:-1]
            error = measure(candidate) - start
            loss = error.mean() + 0.8 * error.max()
            tests.append((loss, candidate, error))
            if loss < best_loss and np.all(error < 0):
                accepted = candidate.copy()
                best_loss = loss
        _, weights, current = min(tests, key=lambda item: item[0])
    return accepted


def fit_ear_depth(base, faces, views, references):
    """r12의 픽셀 좌표와 고정 정합 자료에서 후보 계수를 찾는다. 저장 전에 전체 메시 검수가 필요하다."""
    from scipy.ndimage import binary_erosion

    from . import depth_contours as dc
    from .mannequin_head import world
    from .mannequin_pinna import ear_depth_basis

    if len(views) != VIEW_COUNT or len(references) != VIEW_COUNT:
        raise ValueError("원화와 카메라는 각각 8개가 필요합니다.")
    cases = []
    points = world(base)
    for i, (view, ref) in enumerate(zip(views, references, strict=True)):
        region = ref["regions"]["ear"]
        rows, cols = np.where(region)
        pixels = dc.project(points, i, view)
        # 이웃 삼각형도 포함해 이동 전후의 가림 관계를 다시 계산한다.
        x, y = pixels[:, :2].T
        active = (
            (x >= cols.min() - 18)
            & (x <= cols.max() + 18)
            & (y >= rows.min() - 12)
            & (y <= rows.max() + 12)
        )
        ids, indices = np.unique(faces[active[faces].any(axis=1)], return_inverse=True)
        triangles = indices.reshape(-1, 3)
        _, mask, _, _ = dc.rasterize(points[ids], triangles, i, view)
        valid = binary_erosion(ref["mask"] & mask, iterations=2) & region
        if valid.sum() < 64:
            raise ValueError("귀의 유효 깊이 표본이 부족합니다.")
        cases.append((ids, triangles, valid, ref["calibrated"][valid], region, mask))

    basis = ear_depth_basis(base)

    def score(weights):
        candidate = world(base + basis @ weights)
        errors = []
        for i, (ids, triangles, valid, target, region, original) in enumerate(cases):
            depth, mask, _, _ = dc.rasterize(candidate[ids], triangles, i, views[i])
            # 후보에서 사라진 픽셀까지 같은 표본으로 평가한다.
            actual = np.where(mask[valid], np.maximum(depth[valid], -100), -100)
            errors.append(
                abs(actual - target).mean()
                + 0.00012 * np.sum(region & (mask ^ original))
            )
        return errors

    return fit_depth_weights(score, basis.shape[-1])
