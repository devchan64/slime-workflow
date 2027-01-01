"""r27.74 미간의 짧은 굴곡을 줄이고 세 시점의 경사를 보정한다."""

from functools import partial
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from . import (
    replay_nasion,
    replay_midline,
    replay_inner_brow,
    replay_lashes,
    replay_aperture,
)

SOURCE = "replay-earJoin-r27.74"
DIGEST = "ebcf86001c9779ffd1015b0b56de1155e67944e261bd07cf96bead282c08425c"
CENTERS_MM = tuple(
    (i, j) for i in (3, 6, 9, 12) for j in (822, 828, 834, 840, 846, 852)
)
FILTER_WEIGHT = 0.9999998681804037
OFFSETS_MM = (
    -0.18196264611071256,
    0.16576601929537907,
    -0.19167911007632027,
    0.2195668061848881,
    -0.11801933246331799,
    -0.17777700629293064,
    0.13729831338277168,
    0.23382024575845703,
    -0.13295803413109833,
    -0.02856475830889615,
    0.22020455258352223,
    0.09200925013284443,
    -0.1104701349922637,
    0.18822541422340872,
    -0.07895458219179537,
    -0.20195612946461092,
    0.20343637219809946,
    -0.15133661574521473,
    0.1109511886342606,
    0.00823858567467446,
    0.13238775166042283,
    -0.1970314647722149,
    0.04282731505225771,
    -0.14741604372941314,
)


def shape(points, strength=1.0):
    """0.25mm 단면의 고주파만 억제하고 중심선·안와 내부를 고정한다."""
    strength = replay_inner_brow.validate_strength(strength)
    x, y, z = points.T * 1000
    use = (
        (np.arange(len(points)) < replay_lashes.SOCKET_START)
        & (abs(x) < 14)
        & (y > 817)
        & (y < 859)
        & (z > 73)
    )
    if not strength or not use.any():
        return points.copy()
    grid = replay_nasion.section(points)(
        np.arange(-24, 24.25, 0.25)[:, None], np.arange(798, 871, 0.25)
    )
    if not np.isfinite(grid[96:153, 76:245]).all():
        raise ValueError("미간 단면의 외피가 누락되었습니다.")
    grid = np.nan_to_num(grid, nan=72)
    low = gaussian_filter(grid, 11)
    delta = 2 * low - grid - gaussian_filter(low, 11)
    x, y, z = abs(x[use]), y[use], z[use]
    smooth = replay_aperture.smooth
    window = (
        smooth((14 - x) / 6)
        * smooth(x / 3)
        * smooth((y - 817) / 10)
        * smooth((859 - y) / 9)
        * smooth((z - 73) / 6)
    )
    shift = FILTER_WEIGHT * map_coordinates(delta, [4 * x + 96, 4 * (y - 798)], order=1)
    for (i, j), offset in zip(CENTERS_MM, OFFSETS_MM, strict=True):
        shift += offset * np.exp(-(((x - i) / 3.5) ** 2) - ((y - j) / 6) ** 2)
    result = points.copy()
    result[use, 2] += 0.001 * strength * window * shift
    return result


def from_reviews(root, strength=1.0):
    strength = replay_inner_brow.validate_strength(strength)
    blob, report = replay_midline.review_skin(
        root,
        SOURCE,
        DIGEST,
        partial(shape, strength=strength),
        lighting=True,
        central=True,
    )
    report.update(browStrength=strength)
    return blob, report
