"""반전한 반대 시점의 외곽을 기준 시점에 맞추는 역방향 표본 좌표를 만든다."""

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d, map_coordinates


def exposed_outline(mask, first, last, jump=6):
    """화면 왼쪽에서 배경과 맞닿는 돌출부 하나만 선택한다."""
    if mask.ndim != 2 or not 0 <= first < last < len(mask) or jump <= 0:
        raise ValueError("실루엣 탐색 창을 확인하세요.")
    region = mask[first : last + 1]
    if not region.any(axis=1).all():
        raise ValueError("전경이 없는 행이 있습니다.")
    x = np.argmax(region, axis=1)
    diff = np.diff(x)
    start = np.flatnonzero(diff <= -jump) + 1
    stop = np.flatnonzero(diff >= jump) + 1
    if len(start) != 1 or len(stop) != 1 or stop[0] - start[0] < 12:
        raise ValueError("하나의 연속된 돌출부를 식별하지 못했습니다.")
    rows = np.arange(start[0], stop[0])
    return np.column_stack((x[rows], rows + first)).astype(float)


def arc_fraction(points):
    if (
        points.ndim != 2
        or points.shape[1] != 2
        or len(points) < 2
        or not np.isfinite(points).all()
        or (np.diff(points[:, 1]) <= 0).any()
    ):
        raise ValueError("높이 순서대로 정렬된 유한한 곡선이 필요합니다.")
    x = gaussian_filter1d(points[:, 0].astype(float), 1, mode="nearest")
    length = np.r_[0, np.cumsum(np.hypot(np.diff(x), np.diff(points[:, 1])))]
    return length / length[-1]


def correspondence(target, source):
    """대응 순서를 보존하며 표본 간격이 서로 다른 두 곡선을 호 길이로 맵핑한다."""
    return PchipInterpolator(arc_fraction(source), source, axis=0)(arc_fraction(target))


def inverse_strip(target, source, width, scale):
    """두 영상의 바깥선에서 안쪽으로 동일한 물리 거리만큼 진행한다. 가로 반전은 호출자가 수행한다."""
    if (
        not np.isfinite(scale)
        or scale <= 0
        or type(width) is not int
        or not 1 <= width <= 128
    ):
        raise ValueError("폭과 카메라 비율을 확인하세요.")
    mapped = correspondence(target, source)
    jacobian = np.diff(mapped[:, 1]) / np.diff(target[:, 1]) * scale
    if not np.isfinite(jacobian).all() or (jacobian <= 0).any():
        raise ValueError("좌표가 접힌 구간이 있습니다.")
    grid = np.repeat(mapped[:, None, :], width + 1, axis=1)
    grid[:, :, 0] += np.arange(width + 1) * scale
    return grid, jacobian


def sample_depth(field, grid):
    """배경·결측 표본을 통과하는 보간은 사용하지 않는다."""
    return map_coordinates(
        np.asarray(field, float), [grid[:, :, 1], grid[:, :, 0]], order=1, cval=np.nan
    )


def held_out(target, source, scale=1.0, step=4):
    """양쪽 곡선에서 일정 간격으로 남긴 점만 학습하고 나머지 높이의 외곽을 비교한다."""

    def sparse(line):
        return np.unique(np.r_[np.arange(0, len(line), step), len(line) - 1])

    a, b = sparse(target), sparse(source)
    if len(a) < 3 or len(b) < 3:
        raise ValueError("검증 표본이 부족합니다.")
    mapped = correspondence(target[a], source[b])
    y = target[:, 1]
    predicted = PchipInterpolator(y[a], mapped, axis=0)(y)
    actual = np.interp(predicted[:, 1], source[:, 1], source[:, 0])
    delta = PchipInterpolator(y[a], mapped[:, 0] / scale - target[a, 0])(y)
    test = np.ones(len(y), bool)
    test[a] = False
    return test, abs(actual / scale - delta - target[:, 0])
