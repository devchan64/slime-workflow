"""미간에서 콧등으로 이어지는 피부의 세로 단면을 다듬는다."""

import numpy as np
from scipy.interpolate import LinearNDInterpolator
from scipy.ndimage import gaussian_filter1d, map_coordinates
from . import replay_aperture, replay_lashes

SOURCE = "replay-bridgeFit-r27.50"
DIGEST = "c1acebf95ef1f9baef47f84d6acf12c932f2d67f5eee7615bb72e59020926489"
# 3시점 깊이와 경사 보정량(mm). 가로 위치별로 아래에서 위 순서다.
CENTERS = tuple((i, j) for i in (4, 12, 20) for j in (820, 831, 842, 853))
WEIGHTS = (
    -0.04007992766613239,
    0.001202467642735499,
    0.19631668561484025,
    -0.025673334142545176,
    -0.28250008885566913,
    -0.1002467163849042,
    -0.15147239438442556,
    0.018423686651655828,
    -0.16834354064969065,
    0.3231181389043305,
    0.05933161143135929,
    0.006540863640060242,
)


def section(points):
    """외피 앞면에서만 깊이를 보간한다. 안구와 눈꺼풀 내부는 제외한다."""
    x, y, z = points.T * 1000
    skin = np.arange(len(x)) < replay_lashes.SOCKET_START
    use = skin & (abs(x) < 26) & (y > 795) & (y < 877) & (z > 70)
    return LinearNDInterpolator(np.c_[x[use], y[use]], z[use])


def bend(points, percentile=95):
    """1mm 간격의 깊이 2차 차분 절댓값의 지정 백분위로 급격한 꺾임을 비교한다."""
    lines = section(points)(np.arange(0, 13, 3)[:, None], np.arange(819, 841))
    if not np.isfinite(lines).all():
        raise ValueError("콧등 단면 누락")
    return float(np.percentile(abs(np.diff(lines, n=2, axis=1)), percentile))


def adjust(points):
    """고정된 r27.50에서 세로 방향을 평활화한 뒤 세 시점의 경사 변화를 보상한다."""
    x, y, z = points.T * 1000
    skin = np.arange(len(x)) < replay_lashes.SOCKET_START
    use = skin & (abs(x) < 16) & (y > 809) & (y < 849) & (z > 73)
    X, Y, Z = abs(x[use]), y[use], z[use]
    grid = section(points)(np.arange(0, 16.5, 0.25)[:, None], np.arange(798, 872, 0.25))
    grid = np.where(np.isfinite(grid), grid, 73)
    delta = gaussian_filter1d(grid, 12, axis=1) - grid
    smooth = replay_aperture.smooth
    window = (
        smooth((16 - X) / 7)
        * smooth((Y - 809) / 10)
        * smooth((849 - Y) / 11)
        * smooth((Z - 73) / 6)
    )
    result = points.copy()
    result[use, 2] += (
        0.001 * window * map_coordinates(delta, [4 * X, 4 * (Y - 798)], order=1)
    )
    use = skin & (abs(x) < 27) & (y > 809) & (y < 865) & (z > 72)
    X, Y, Z = abs(x[use]), y[use], z[use]
    window = (
        smooth((27 - X) / 8)
        * smooth((Y - 809) / 10)
        * smooth((865 - Y) / 12)
        * smooth((Z - 72) / 7)
    )
    fields = np.array(
        [
            window * np.exp(-(((X - i) / 8) ** 2) - ((Y - j) / 12) ** 2)
            for i, j in CENTERS
        ]
    ).T
    result[use, 2] += 0.001 * (fields @ WEIGHTS)
    return result


def fit_profile(points, fitted):
    """양측 윤곽을 맞추기 위해 콧등 중심을 최대 0.30mm 뒤로 이동한다."""
    x, y, z = points.T * 1000
    region = (
        (abs(x) < 13)
        & (y > 810)
        & (y < 851)
        & (z > 74)
        & (np.arange(len(points)) < replay_lashes.SOCKET_START)
    )
    lateral, height, depth = abs(x[region]), y[region], z[region]
    smooth = replay_aperture.smooth
    window = (
        smooth((13 - lateral) / 5)
        * smooth((height - 810) / 6)
        * smooth((851 - height) / 6)
        * smooth((depth - 74) / 6)
    )
    result = fitted.copy()
    result[region, 2] -= (
        0.0003 * np.exp(-((lateral / 5) ** 2) - ((height - 830) / 10) ** 2) * window
    )
    return result


def transverse_bend(points):
    """미간의 세로 줄무늬를 찾기 위해 1mm 간격의 가로 단면 굴곡을 측정한다."""
    lines = section(points)(np.arange(-9, 10)[:, None], np.arange(822, 854))
    if not np.isfinite(lines).all():
        raise ValueError("미간 가로 단면 누락")
    return float(np.percentile(abs(np.diff(lines, n=2, axis=0)), 95))
