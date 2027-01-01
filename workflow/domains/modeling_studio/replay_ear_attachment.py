"""r27.76의 실제 가시 윤곽에 맞춘 대칭 변위와 귀 뒤 단면 조절."""

from functools import partial
import hashlib
import numpy as np
from . import replay_brow, replay_ear_position as base, work_review
from .replay_aperture import smooth

ANGLE = "earAngleDeg"
THICKNESS = "earRearMm"
DEFAULT_ANGLE = -0.5
DEFAULT_THICKNESS = -0.8
CENTERS_MM = tuple(
    (i, j, k) for i in (66, 88) for j in (784, 812, 840) for k in (-30, -10, 10)
)
# 8개 가시 윤곽을 양방향으로 정합한 18개 제어점의 XYZ 변위(mm).
OFFSETS_MM = (
    (0.3579170714611757, 0.44974818948259476, 2.009529085354735),
    (-1.7134807600011794, 1.2707194179916546, 1.8536471476334953),
    (-0.6854577097346892, -0.7527504028853569, -1.0143414025578745),
    (-1.1894673649861365, 0.3178693751556838, 4.26379002905431),
    (-1.3056143393147184, 0.7746899182149474, 1.6964057379066109),
    (1.0057276059884424, 0.30024358588556055, -4.633950004088083),
    (0.24411076692275333, -0.838235998385907, 2.7741194668621914),
    (-0.39436178124881516, 0.19904305361798164, 1.9788758375949393),
    (1.6880215683606463, -0.9455988289993569, 1.5133726850383096),
    (-0.10337575021642899, -0.6482998050165202, -1.327051682074285),
    (0.5795475171509297, -0.35689685553016215, -0.48534778121344774),
    (2.2589811293923256, 0.025710007110140952, 1.9379959575092978),
    (-0.9461083319230066, -0.23184937376593878, -4.940509858007238),
    (0.12579662758511195, 0.1859700448504066, 1.8569641479228574),
    (2.6099749066537727, -0.511599910738471, 1.926214279406572),
    (0.7421420825811518, 1.2276108858280677, -1.83167909983275),
    (-1.3239765521483733, -1.092609970743624, 0.0701523513246593),
    (2.705569321183857, -1.004086588225122, 1.7287489572350463),
)


def validate(angle, thickness):
    if type(angle) not in (int, float) or not -3 <= angle <= 3:
        raise ValueError("귀 회전 보정은 -3~3도 범위입니다.")
    if type(thickness) not in (int, float) or not -1 <= thickness <= 1:
        raise ValueError("귀 뒤쪽 깊이 보정은 -1~1mm 범위입니다.")


def shape(points, angle=DEFAULT_ANGLE, thickness=DEFAULT_THICKNESS):
    """고정 정합 이후의 추가 회전과 뒤쪽 면의 깊이만 각각 조절한다."""
    validate(angle, thickness)
    x, y, z = points.T * 1000
    active = (abs(x) > 51) & (y > 763) & (y < 869) & (z > -68) & (z < 41)
    x, y, z = x[active], y[active], z[active]
    side = np.sign(x)
    x = abs(x)
    window = (
        smooth((x - 51) / 17)
        * smooth((y - 763) / 24)
        * smooth((869 - y) / 30)
        * smooth((z + 68) / 36)
        * smooth((41 - z) / 30)
    )
    bases = np.stack(
        [
            window
            * np.exp(-(((x - i) / 16) ** 2) - ((y - j) / 21) ** 2 - ((z - k) / 17) ** 2)
            for i, j, k in CENTERS_MM
        ],
        axis=1,
    )
    shift = bases @ np.asarray(OFFSETS_MM)
    weight = (
        smooth((x - 69) / 16)
        * smooth((y - 782) / 16)
        * smooth((846 - y) / 11)
        * smooth((-z - 8) / 12)
    )
    turn = np.radians(angle) * weight
    lateral = x - 74
    depth = z + 16
    shift[:, 0] += lateral * (np.cos(turn) - 1) - depth * np.sin(turn)
    shift[:, 0] *= side
    shift[:, 2] += (
        lateral * np.sin(turn)
        + depth * (np.cos(turn) - 1)
        - thickness * weight * smooth((-z - 24) / 6)
    )
    result = points.copy()
    result[active] += 0.001 * shift
    return result


def from_reviews(root, angle=DEFAULT_ANGLE, thickness=DEFAULT_THICKNESS):
    validate(angle, thickness)
    item = work_review.entries(root).get(base.SOURCE)
    if not item:
        raise ValueError("r27.76 미간 검수본이 필요합니다.")
    blob = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(blob).hexdigest() != base.DIGEST:
        raise ValueError("귀 부착각 보정 기준본을 확인하세요.")
    result = replay_brow.build(blob, partial(shape, angle=angle, thickness=thickness))
    return result, dict(
        stages=[dict(reviewId=base.SOURCE, sha256=base.DIGEST)],
        earAngleDeg=angle,
        earRearMm=thickness,
    )
