"""r27.105의 귓불 측면을 원화 8방향 깊이로 정합한 대칭 변위다."""

import hashlib
from itertools import product
import numpy as np
from . import geometry, lip_profile, replay_brow, work_review, surface
from .replay_aperture import smooth

STAGE = "lobuleWidth"
SOURCE = "replay-lobuleJoin-r27.105"
STRENGTH = "lobuleWidthStrength"
DIGEST = "553a778ff24dfb6f214f6dfe582c8037cb5208ebb42c28510256fd2bd7e4b19f"
CENTERS_MM = tuple(product((61, 72), (782, 791, 798), (-19, -10, -1)))
OFFSETS_MM = (
    1.3059,
    -0.4295,
    1.5414,
    1.4036,
    0.2729,
    1.354,
    0.9174,
    -0.9046,
    0.6613,
    -0.4606,
    -1.1244,
    -0.0077,
    1.5057,
    1.0056,
    -0.0231,
    1.1121,
    -0.3265,
    0.036,
)


def shape(points, strength):
    """높이와 앞뒤 좌표는 유지하고 하악각 근처의 측방 변위를 별도로 감쇠한다."""
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("귓불 폭 강도는 0~1 범위입니다.")
    result = points.copy()
    x, y, z = points.T * 1000
    fade = (
        smooth((abs(x) - 54) / 9)
        * smooth((y - 770) / 9)
        * smooth((806 - y) / 9)
        * smooth((z + 33) / 10)
        * smooth((13 - z) / 10)
    )
    ids = np.flatnonzero(fade > 0)
    u, v, w = abs(x[ids]), y[ids], z[ids]
    delta = np.zeros(len(ids))
    for (a, b, c), offset in zip(CENTERS_MM, OFFSETS_MM, strict=True):
        delta += offset * np.exp(
            -(((u - a) / 8) ** 2) - ((v - b) / 7) ** 2 - ((w - c) / 8) ** 2
        )
    delta -= 0.35 * np.exp(
        -(((u - 61) / 5) ** 2) - ((v - 779) / 5) ** 2 - ((w - 5) / 6) ** 2
    )
    result[ids, 0] += strength * 0.001 * np.sign(x[ids]) * fade[ids] * delta
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.105 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("귓불 폭 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        deformation=stats,
    )
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
