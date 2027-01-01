"""r27.82 미간과 안와 내부를 유지하며 눈썹 아래 경사를 조절한다."""

from functools import partial

import numpy as np
from . import replay_midline, replay_lashes, replay_aperture, replay_inner_brow

SOURCE = "replay-upperBrow-r27.82"
DIGEST = "6f74fd0f68f5e0e2dc442b163ce3f05cb940b5a1dd04986c8f6082baf101a8f2"
CENTERS_MM = tuple((x, y) for x in (14, 21, 28) for y in (825, 835, 845, 855))
OFFSETS_MM = (
    0.7228757281692741,
    0.009716092691049161,
    -0.20346339125274246,
    0.336527974056459,
    0.5491875624793409,
    0.048020323533561525,
    -0.37013636929538896,
    0.19237520287486018,
    0.21134137165170866,
    0.365026075504047,
    0.144241462878239,
    0.39725748918269804,
)


SPLIT_OFFSETS_MM = (
    -0.03348138117838585,
    0.33528210879950804,
    -0.013023920495665033,
    0.3322990149789128,
    0.6999999999998028,
    -0.6999999999030639,
    0.09708423998084206,
    -0.25556639541998044,
    0.6999999999517105,
    0.6485227260407539,
    -0.06946538224789994,
    -0.017320051200957982,
)


def shape(points, strength=1.0, *, offsets=OFFSETS_MM):
    """3시점에서 추정한 완만한 대칭 변위를 중심에서 13mm 바깥의 피부에만 적용한다."""
    strength = replay_inner_brow.validate_strength(strength)
    result = points.copy()
    x, y, z = points.T * 1000
    region = (
        (np.arange(len(x)) < replay_lashes.SOCKET_START)
        & (abs(x) > 13)
        & (abs(x) < 35)
        & (y > 815)
        & (y < 867)
        & (z > 69)
    )
    x, y, z = abs(x[region]), y[region], z[region]
    smooth = replay_aperture.smooth
    weight = (
        smooth((x - 13) / 7)
        * smooth((35 - x) / 9)
        * smooth((y - 815) / 10)
        * smooth((867 - y) / 12)
        * smooth((z - 69) / 6)
    )
    displacement = np.zeros_like(x)
    for (center, height), offset in zip(CENTERS_MM, offsets, strict=True):
        displacement += offset * np.exp(
            -(((x - center) / 8) ** 2) - ((y - height) / 10) ** 2
        )
    result[region, 2] += 0.001 * strength * weight * displacement
    return result


def from_reviews(root, strength=1.0, *, offsets=OFFSETS_MM, split_brow=False):
    strength = replay_inner_brow.validate_strength(strength)
    blob, report = replay_midline.review_skin(
        root,
        SOURCE,
        DIGEST,
        partial(shape, strength=strength, offsets=offsets),
        lighting=True,
        central=True,
        ripple=True,
        split_brow=split_brow,
    )
    report.update(browStrength=strength)
    return blob, report


def split_from_reviews(root, strength=1.0):
    """가까운 눈과 먼 눈을 별도로 정합한 좌우 대칭 조형본을 반환한다."""
    return from_reviews(root, strength, offsets=SPLIT_OFFSETS_MM, split_brow=True)
