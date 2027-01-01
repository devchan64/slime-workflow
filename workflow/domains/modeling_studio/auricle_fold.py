"""r27.99의 귀 내부를 여섯 개의 국소 변위로 조정한다."""

import hashlib

import numpy as np

from . import geometry, lip_profile, replay_brow, replay_lashes, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-facialDetail-r27.99"
DIGEST = "c368c8a07987095542b19c090bf23933f722dadb6fbc9d74aa8462fd0793fc06"
STAGE = "auricleFold"
STRENGTH = "foldStrength"


def shape(points, strength):
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("귀 내부 굴곡 강도는 0~1 범위입니다.")
    x, y, z = points.T * 1000
    u = -z
    fade = (
        smooth((abs(x) - 66) / 6)
        * smooth((94 - abs(x)) / 7)
        * smooth((y - 794) / 8)
        * smooth((841 - y) / 7)
        * smooth((u - 3) / 7)
        * smooth((34 - u) / 6)
    )
    fade[replay_lashes.SOCKET_START :] = 0

    def bump(a, h, w, r, m=0):
        return fade * np.exp(-(((u - a - m * (y - h)) / w) ** 2) - ((y - h) / r) ** 2)

    fields = np.array(
        [
            bump(9, 814, 3.8, 5),
            bump(16, 812, 6, 8, 0.25),
            bump(21, 821, 4, 10, -0.8),
            bump(14, 825, 6, 4),
            bump(26, 813, 4, 10),
            bump(16, 802, 6, 3),
        ]
    )
    result = points.copy()
    result[:, 0] += (
        0.001
        * strength
        * np.sign(x)
        * (np.array([1, -2.8, 2.2, -1.5, 1, -0.3]) @ fields)
    )
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.99 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("귀 내부 굴곡 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = {
        "stages": [{"reviewId": SOURCE, "sha256": DIGEST}],
        "deformation": stats,
        STRENGTH: strength,
    }
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
