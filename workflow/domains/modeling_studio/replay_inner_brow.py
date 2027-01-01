"""r27.59의 미간 중심과 눈꺼풀을 고정하고 안쪽 눈두덩을 대칭 조형한다."""

from functools import partial
import math

import numpy as np

from . import replay_aperture, replay_lashes, replay_midline

SOURCE = "replay-midline-r27.59"
DIGEST = "8634dfe0dd8406173e199824271eac57d1e504df1a8766db1140fdcf0e440d82"
CENTERS_MM = tuple((x, y) for x in (9, 17, 25) for y in (825, 835, 845, 855))
# 세 시점의 깊이와 경사를 함께 비교하고 세로 단면의 꺾임을 제한한 변위다.
OFFSETS_MM = (
    -0.004794607803878695,
    -0.02269005171428204,
    0.16009160944469578,
    -0.0742086801255157,
    0.11740172011074108,
    0.09679703229022511,
    -0.1053396248755229,
    0.0007934558951466039,
    0.22668720948561408,
    0.21176055488774237,
    -0.2588251945946041,
    -0.2704603735214117,
)


ORBIT_SOURCE = "replay-innerBrow-r27.60"
ORBIT_DIGEST = "48c4604c423d1432e84106b2e592eafaa7236c1662f855d76b4e34684c772773"
ORBIT_CENTERS = tuple((x, y) for x in (13, 18, 23, 28) for y in (831, 838, 845, 852))
# 고정 피부의 깊이·경사, 양방향 조명과 인접 정점 법선 차이를 함께 고려한 변위(mm).
ORBIT_OFFSETS = (
    -0.1152650079770293,
    0.2295106066304265,
    -0.03279466669758459,
    -0.06974308214776412,
    0.48575920329646793,
    -0.4751535725747929,
    0.04931099411393131,
    -0.13665497885158304,
    0.13510333353174628,
    -0.0005179534503782946,
    0.253770759902174,
    -0.20030791981266177,
    -0.107166729961349,
    -0.10892106639938018,
    0.7999999999994033,
    -0.21643839100260162,
)


def validate_strength(value):
    if (
        type(value) not in (float, int)
        or not 0 <= value <= 1
        or not math.isfinite(value)
    ):
        raise ValueError("눈두덩 조형 강도는 0부터 1 사이의 수로 지정하세요.")
    return float(value)


def shape(points, strength=1.0, *, orbit=False):
    """미간 중앙을 보존하며 각 단계에서 정합한 외피 변위를 적용한다."""
    start, ramp, depth_ramp, width, height_scale = (
        (10, 6, 6, 6, 8) if orbit else (3, 9, 5, 8, 11)
    )
    centers, offsets = (
        (ORBIT_CENTERS, ORBIT_OFFSETS) if orbit else (CENTERS_MM, OFFSETS_MM)
    )
    strength = validate_strength(strength)
    x, y, z = points.T * 1000
    use = (
        (np.arange(len(points)) < replay_lashes.SOCKET_START)
        & (abs(x) > start)
        & (abs(x) < 32)
        & (y > 808)
        & (y < 873)
        & (z > 69)
    )
    lateral, height, depth = abs(x[use]), y[use], z[use]
    smooth = replay_aperture.smooth
    window = (
        smooth((lateral - start) / ramp)
        * smooth((32 - lateral) / 9)
        * smooth((height - 808) / 13)
        * smooth((873 - height) / 12)
        * smooth((depth - 69) / depth_ramp)
    )
    fields = np.stack(
        [
            window
            * np.exp(
                -(((lateral - i) / width) ** 2) - ((height - j) / height_scale) ** 2
            )
            for i, j in centers
        ],
        axis=1,
    )
    result = points.copy()
    result[use, 2] += 0.001 * strength * (fields @ offsets)
    return result


def from_reviews(root, strength=1.0):
    strength = validate_strength(strength)
    blob, report = replay_midline.review_skin(
        root, SOURCE, DIGEST, partial(shape, strength=strength)
    )
    report.update(browStrength=strength)
    return blob, report


def orbit_from_reviews(root, strength=1.0):
    strength = validate_strength(strength)
    blob, report = replay_midline.review_skin(
        root,
        ORBIT_SOURCE,
        ORBIT_DIGEST,
        partial(shape, strength=strength, orbit=True),
        lighting=True,
    )
    report.update(browStrength=strength)
    return blob, report
