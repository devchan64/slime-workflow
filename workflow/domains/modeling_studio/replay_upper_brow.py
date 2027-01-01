"""미간 위쪽의 세로 띠를 완화하면서 세 방향 깊이 오차를 보정한다."""

from functools import partial
import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates
from . import (
    replay_aperture,
    replay_inner_brow,
    replay_lashes,
    replay_midline,
    replay_glabella_volume as volume,
    replay_nasion,
)

OFFSETS_MM = (
    0.08776380725483962,
    -0.011966591790968938,
    0.021552863078261132,
    -0.14938646025500626,
    0.2266237094362001,
    -0.15541788502436577,
    -0.06539771388548947,
    0.12355722006398634,
    -0.34617139590520013,
    0.28527724131304677,
    -0.16854537455803845,
    -0.06177285296974984,
    0.20693323256897453,
    -0.1515612302309616,
    0.1059565812120037,
)


def shape(points, strength=1.0):
    """0.25mm 단면 격자에서 가로 2.75mm, 세로 1mm 폭으로 완화하고 넓은 경사를 복원한다."""
    result = volume.shape(points, strength, offsets=OFFSETS_MM)
    if not strength:
        return result
    grid = replay_nasion.section(points)(
        np.arange(-27, 27.25, 0.25)[:, None], np.arange(798, 871, 0.25)
    )
    if not np.isfinite(grid[108:173, 156:275]).all():
        raise ValueError("미간 위쪽 단면이 부족합니다.")
    grid = np.nan_to_num(grid, nan=72)
    sigma = (11, 4)
    low = gaussian_filter(grid, sigma)
    delta = low - grid - 0.85 * (gaussian_filter(low, sigma) - low)
    x, y, z = points.T * 1000
    skin = (
        (np.arange(len(points)) < replay_lashes.SOCKET_START)
        & (abs(x) < 20)
        & (y > 837)
        & (y < 870)
        & (z > 73)
    )
    x, y, z = abs(x[skin]), y[skin], z[skin]
    smooth = replay_aperture.smooth
    window = (
        smooth((20 - x) / 8)
        * smooth((y - 837) / 10)
        * smooth((870 - y) / 9)
        * smooth((z - 73) / 6)
    )
    shift = map_coordinates(delta, [4 * x + 108, 4 * (y - 798)], order=1)
    result[skin, 2] += 0.001 * strength * window * shift
    return result


def from_reviews(root, strength=1.0):
    strength = replay_inner_brow.validate_strength(strength)
    blob, report = replay_midline.review_skin(
        root,
        volume.SOURCE,
        volume.DIGEST,
        partial(shape, strength=strength),
        lighting=True,
        central=True,
        ripple=True,
    )
    report.update(browStrength=strength)
    return blob, report
