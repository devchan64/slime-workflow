"""r27.79 미간의 중앙 높이와 양쪽 눈두덩으로 이어지는 경사를 함께 맞춘다."""

from functools import partial
import numpy as np
from . import replay_aperture, replay_inner_brow, replay_lashes, replay_midline

SOURCE = "replay-earRelief-r27.79"
DIGEST = "ca21da9614fd8fabcb126e1e1891c517acbc44dafd61fd87086af5af34d02733"
CENTER_HEIGHTS = (824, 837, 850)
SIDE_CENTERS = tuple((i, j) for i in (6, 10, 16) for j in (824, 835, 846, 857))
OFFSETS_MM = (
    0.07495625253517443,
    0.16631439563729797,
    -0.3424029833668515,
    -0.09219441637302568,
    -0.00391312182497992,
    0.28628831364355734,
    0.04665249516722464,
    0.13435747787316515,
    -0.03270637429875703,
    -0.09709539458615829,
    -0.06185515109132226,
    -0.1621332147940399,
    -0.08732790897197071,
    0.12540311841750532,
    0.0822477258560765,
)


def shape(points, strength=1.0, *, offsets=OFFSETS_MM):
    """정면과 양쪽 사선의 깊이·경사 잔차에 맞춘 대칭 변위를 외피 깊이에만 적용한다."""
    strength = replay_inner_brow.validate_strength(strength)
    result = points.copy()
    x, y, z = points.T * 1000
    skin = (
        (np.arange(len(points)) < replay_lashes.SOCKET_START)
        & (abs(x) < 21)
        & (y > 811)
        & (y < 865)
        & (z > 73)
    )
    x, y, z = abs(x[skin]), y[skin], z[skin]
    smooth = replay_aperture.smooth
    window = (
        smooth((21 - x) / 7)
        * smooth((y - 811) / 12)
        * smooth((865 - y) / 12)
        * smooth((z - 73) / 6)
    )
    fields = [
        np.exp(-((x / 12) ** 2) - ((y - height) / 12) ** 2) for height in CENTER_HEIGHTS
    ]
    for radius, height in SIDE_CENTERS:
        distance = (x / radius) ** 2
        fields.append(distance * np.exp(1 - distance - ((y - height) / 9) ** 2))
    result[skin, 2] += (
        0.001 * strength * window * (np.column_stack(fields) @ offsets)
    )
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
        ripple=True,
    )
    report.update(browStrength=strength)
    return blob, report
