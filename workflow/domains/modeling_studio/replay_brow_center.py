"""r27.63의 미간 중심을 정면과 양 사선에서 맞춘 대칭 변위로 재현한다."""

from functools import partial
import numpy as np
from . import replay_inner_brow, replay_aperture, replay_lashes, replay_midline

SOURCE = "replay-canthus-r27.63"
DIGEST = "98262c2a41c38888d79d6834caf2536c8cb0fc3434cb5e4efc22e31584854dc2"
CENTERS_MM = tuple((i, j) for i in (0, 5, 10) for j in (820, 829, 838, 847, 856))
OFFSETS_MM = (
    0.05979916,
    0.1043895,
    -0.02170107,
    -0.15860674,
    -0.11854259,
    0.08347098,
    0.15700699,
    0.08848586,
    0.00537758,
    -0.04367188,
    0.02849968,
    0.05984502,
    0.05570872,
    0.04093791,
    0.00436779,
)


def shape(points):
    """중심에서 기울기가 끊기지 않도록 좌우 가우스 함수를 합산한다."""
    x, y, z = points.T * 1000
    use = (
        (np.arange(len(points)) < replay_lashes.SOCKET_START)
        & (abs(x) < 9)
        & (y > 811)
        & (y < 862)
        & (z > 73)
    )
    x, y, z = abs(x[use]), y[use], z[use]
    smooth = replay_aperture.smooth
    window = (
        smooth((9 - x) / 5)
        * smooth(x / 3)
        * smooth((y - 811) / 10)
        * smooth((862 - y) / 10)
        * smooth((z - 73) / 6)
    )
    displacement = np.zeros_like(x)
    for (i, j), weight in zip(CENTERS_MM, OFFSETS_MM, strict=True):
        lateral = np.exp(-(((x - i) / 5) ** 2)) + np.exp(-(((x + i) / 5) ** 2))
        displacement += weight * lateral * np.exp(-(((y - j) / 9) ** 2))
    result = points.copy()
    result[use, 2] += 0.001 * window * displacement
    return result


def from_reviews(root):
    return replay_midline.review_skin(
        root, SOURCE, DIGEST, shape, lighting=True, central=True
    )


def blend(points):
    """중심선 양쪽 6mm에서 최대 변위를 주고 바깥 안와에 닿기 전에 감쇠한다."""
    x, y, z = points.T * 1000
    use = (
        (np.arange(len(points)) < replay_lashes.SOCKET_START)
        & (abs(x) < 20)
        & (y > 811)
        & (y < 862)
        & (z > 73)
    )
    x, y, z = abs(x[use]), y[use], z[use]
    smooth = replay_aperture.smooth
    window = (
        smooth((20 - x) / 5)
        * smooth((y - 811) / 10)
        * smooth((862 - y) / 10)
        * smooth((z - 73) / 6)
    )
    height = 0.35 * np.exp(-(((y - 829) / 12) ** 2)) - 0.22 * np.exp(
        -(((y - 850) / 10) ** 2)
    )
    radius_squared = (x / 6) ** 2
    result = points.copy()
    result[use, 2] += (
        0.001 * window * height * radius_squared * np.exp(1 - radius_squared)
    )
    return result


def blend_from_reviews(root):
    return replay_midline.review_skin(
        root, SOURCE, DIGEST, blend, lighting=True, central=True
    )


# r27.63의 중앙·바깥 피부와 가로·세로 단면을 함께 맞춘 좌우 대칭 변위(mm).
FIT_CENTERS_MM = tuple(
    (radius, y) for radius in (4, 7, 12) for y in (820, 829, 838, 847, 856)
)
FIT_WEIGHTS_MM = (
    -0.011499030881889381,
    0.03903086966159749,
    0.02396701656524662,
    0.051330007098550484,
    -0.3726553734916161,
    0.21503289358773145,
    0.41369827186056973,
    -0.32931088732153957,
    0.324636459114558,
    -0.16125937432968557,
    -0.0949621492573509,
    -0.1566458664513022,
    -0.08660074678625275,
    0.10716315250613115,
    -0.08450925035349605,
)


def fit_sections(points, *, strength=1.0):
    """미간 중앙과 양옆을 함께 조절하고 중심선과 눈꺼풀 정점을 고정한다."""
    x, y, z = points.T * 1000
    use = (
        (np.arange(len(points)) < replay_lashes.SOCKET_START)
        & (abs(x) < 21)
        & (y > 811)
        & (y < 862)
        & (z > 73)
    )
    x, y, z = abs(x[use]), y[use], z[use]
    smooth = replay_aperture.smooth
    window = (
        smooth((21 - x) / 6)
        * smooth((y - 811) / 10)
        * smooth((862 - y) / 10)
        * smooth((z - 73) / 6)
    )
    change = np.zeros_like(x)
    for (radius, height), weight in zip(FIT_CENTERS_MM, FIT_WEIGHTS_MM, strict=True):
        distance = (x / radius) ** 2
        change += weight * distance * np.exp(1 - distance - ((y - height) / 9) ** 2)
    result = points.copy()
    result[use, 2] += 0.001 * window * change * strength
    return result


def fit_from_reviews(root, strength=1.0):
    strength = replay_inner_brow.validate_strength(strength)
    blob, report = replay_midline.review_skin(
        root,
        SOURCE,
        DIGEST,
        partial(fit_sections, strength=strength),
        lighting=True,
        central=True,
    )
    report.update(browStrength=strength)
    return blob, report
