"""r27.106에서 귀 부착각과 이개강 깊이를 독립 조절한다."""

import hashlib
import numpy as np
from . import geometry, lip_profile, replay_brow, surface, work_review
from .replay_aperture import smooth

STAGE = "auricleTurn"
SOURCE = "replay-lobuleWidth-r27.106"
DIGEST = "997b541fe174ce503f698db262d9856e3fa63f81892cf919574df23d09735b9c"
ANGLE = "auricleTurnDeg"
BOWL = "conchaInsetMm"
DEFAULT_ANGLE = 6
DEFAULT_BOWL = 1


def shape(points, angle, bowl):
    """좌우 반사 좌표에서 회전시키며 귓불 아래와 관자놀이 쪽 변위를 감쇠한다."""
    if type(angle) not in (int, float) or not -6 <= angle <= 12:
        raise ValueError("귓바퀴 회전각은 -6~12도입니다.")
    if type(bowl) not in (int, float) or not -1.5 <= bowl <= 1.5:
        raise ValueError("이개강 깊이는 -1.5~1.5mm입니다.")
    x, y, z = points.T * 1000
    u = abs(x)
    mask = (
        smooth((u - 63) / 11)
        * smooth((y - 786) / 14)
        * smooth((853 - y) / 12)
        * smooth((z + 53) / 10)
        * smooth((6 - z) / 13)
    )
    turn = np.deg2rad(angle) * mask
    a, b = u - 77, z + 36
    result = points.copy()
    inset = np.exp(-(((z + 18) / 6) ** 2) - ((y - 812) / 7) ** 2) * smooth((u - 62) / 8)
    result[:, 0] += (
        0.001
        * np.sign(x)
        * (a * (np.cos(turn) - 1) - b * np.sin(turn) - bowl * inset * mask)
    )
    result[:, 2] += 0.001 * (b * (np.cos(turn) - 1) + a * np.sin(turn))
    return result


def from_reviews(root, angle=DEFAULT_ANGLE, bowl=DEFAULT_BOWL):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.106 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), angle, bowl
    )


def apply_generated(blob, angle, bowl):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("귓바퀴 회전 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, angle, bowl)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(stages=[dict(reviewId=SOURCE, sha256=DIGEST)], deformation=stats)
    report.update({ANGLE: angle, BOWL: bowl})
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
