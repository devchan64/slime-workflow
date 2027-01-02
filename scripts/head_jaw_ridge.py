"""정합된 측면 깊이에서 인접 열의 연속성을 고려해 하악선을 찾는다."""

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter


def trace_ridge(
    depth, mask, columns, rows, *, sigma=2.0, margin=3, max_step=3, penalty=0.04
):
    """원화와 메시 각각 독립적으로 계산한다. 가려진 구간을 임의 연결하지 않는다."""
    field = np.asarray(depth, dtype=float)
    valid = np.asarray(mask, dtype=bool)
    if (
        field.ndim != 2
        or field.shape != valid.shape
        or not np.isfinite(field[valid]).all()
    ):
        raise ValueError("깊이와 마스크를 확인하세요.")
    left, right = columns
    top, bottom = rows
    height, width = field.shape
    if not (
        0 <= left < right <= width
        and 0 <= top < bottom <= height
        and height >= 2
        and sigma > 0
        and margin >= 0
        and max_step >= 1
        and penalty >= 0
    ):
        raise ValueError("하악선 탐색 범위를 확인하세요.")
    smooth = gaussian_filter(np.where(valid, field, 0.0), sigma) / np.maximum(
        1e-6, gaussian_filter(valid.astype(float), sigma)
    )
    gradient = -np.gradient(smooth, axis=0)[top:bottom, left:right]
    keep = distance_transform_edt(valid)[top:bottom, left:right] > margin
    scale = np.percentile(gradient[keep], 95) if keep.any() else 0
    if scale <= 0:
        raise ValueError("깊이 경계가 없습니다.")
    strength = np.where(keep, gradient / scale, -np.inf)
    positions = np.arange(bottom - top)
    jumps = positions[:, None] - positions
    cost = np.where(abs(jumps) <= max_step, penalty * jumps**2, np.inf)
    best = strength[:, 0]
    parents = []
    for column in strength.T[1:]:
        choices = best[None, :] - cost
        parents.append(choices.argmax(axis=1))
        best = column + choices.max(axis=1)
    if not np.isfinite(best).any():
        raise ValueError("연속된 하악선 경로가 없습니다.")
    path = [best.argmax()]
    for previous in reversed(parents):
        path.append(previous[path[-1]])
    return np.asarray(path[::-1]) + top


def vertical_relief(depth, reference, mask, *, sigma=10.0, retain=0.96):
    """같은 깊이 척도의 측면 두 장에서 가로 홈을 줄일 좌우 폭 보정량을 구한다."""
    valid = np.asarray(mask, dtype=bool)
    actual = np.asarray(depth, dtype=float)
    target = np.asarray(reference, dtype=float)
    if actual.ndim != 2 or actual.shape != target.shape or actual.shape != valid.shape:
        raise ValueError("정합된 깊이 두 장과 공통 마스크가 필요합니다.")
    if not (0 <= retain <= 1 and sigma > 0) or not valid.any():
        raise ValueError("유효한 보정 범위를 지정하세요.")
    residual = np.zeros_like(actual)
    residual[valid] = actual[valid] - target[valid]
    if not np.isfinite(residual).all():
        raise ValueError("유효 영역에 깊이 누락이 있습니다.")
    kernel = (sigma, 1.5)
    weight = gaussian_filter(valid.astype(float), kernel)
    broad = gaussian_filter(residual, kernel) / np.maximum(weight, 1e-8)
    return np.where(valid, retain * broad - residual, 0.0)
