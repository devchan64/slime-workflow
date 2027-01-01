"""r27.74의 미간 중심 높이를 고정하고 세로 음영 띠를 완화한다."""

from functools import partial
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from . import (
    replay_nasion,
    replay_midline,
    replay_inner_brow,
    replay_lashes,
    replay_aperture,
    replay_glabella_fit,
)

CENTERS_MM = tuple((i, j) for i in (5, 9, 15) for j in (824, 835, 846, 857))
FILTER_WEIGHT = 0.9395833599586997
OFFSETS_MM = (
    0.06885773614613074,
    -0.004736804022697253,
    -0.03874219624046303,
    -0.09849476366224393,
    0.04044220337891151,
    -0.03853920515962885,
    0.08350860772901762,
    -0.023788613772058226,
    -0.030409216956962325,
    -0.061004780871764225,
    0.022174610216664732,
    -0.0060379568268371375,
)


def profile_delta(points):
    """0.25mm 격자에서 가로로 더 넓게 평활화하고 각 행의 중심 높이를 복원한다."""
    lateral = np.arange(-24, 24.25, 0.25)
    grid = replay_nasion.section(points)(lateral[:, None], np.arange(798, 871, 0.25))
    if not np.isfinite(grid[96:149, 76:253]).all():
        raise ValueError("미간 단면의 외피가 누락되었습니다.")
    grid = np.nan_to_num(grid, nan=72)
    sigma = (7, 3)
    low = gaussian_filter(grid, sigma)
    delta = low - grid - 0.35 * (gaussian_filter(low, sigma) - low)
    return delta - delta[len(lateral) // 2] * np.exp(-((lateral[:, None] / 8) ** 2))


def shape(points, strength=1.0):
    """눈꺼풀 안쪽과 중심선을 유지하며 넓은 경사 보정을 더한다."""
    strength = replay_inner_brow.validate_strength(strength)
    result = points.copy()
    if not strength:
        return result
    x, y, z = points.T * 1000
    use = (
        (np.arange(len(points)) < replay_lashes.SOCKET_START)
        & (abs(x) < 21)
        & (y > 811)
        & (y < 865)
        & (z > 73)
    )
    x, y, z = abs(x[use]), y[use], z[use]
    s = replay_aperture.smooth
    local = s((13 - x) / 6) * s((y - 817) / 12) * s((861 - y) / 10) * s((z - 73) / 6)
    correction = map_coordinates(
        profile_delta(points), [4 * x + 96, 4 * (y - 798)], order=1
    )
    shift = FILTER_WEIGHT * local * correction
    window = s((21 - x) / 7) * s((y - 811) / 12) * s((865 - y) / 12) * s((z - 73) / 6)
    for (radius, height), offset in zip(CENTERS_MM, OFFSETS_MM, strict=True):
        distance = (x / radius) ** 2
        shift += (
            offset * window * distance * np.exp(1 - distance - ((y - height) / 9) ** 2)
        )
    result[use, 2] += 0.001 * strength * shift
    return result


def from_reviews(root, strength=1.0):
    strength = replay_inner_brow.validate_strength(strength)
    blob, report = replay_midline.review_skin(
        root,
        replay_glabella_fit.SOURCE,
        replay_glabella_fit.DIGEST,
        partial(shape, strength=strength),
        lighting=True,
        central=True,
        ripple=True,
    )
    report.update(browStrength=strength)
    return blob, report
