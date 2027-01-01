"""정면의 폭·높이를 고정하고 귓바퀴의 앞뒤 길이를 측면 원화에 맞춘다."""

import hashlib

import numpy as np

from . import geometry, lip_profile, replay_brow, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-helixArc-r27.126"
DIGEST = "1448ed6705d5d60deead5a2ec6335a7380834ecca2e65973943905f3e6e641b2"
STAGE = "helixSpan"
STRENGTH = "helixSpanStrength"


def shape(points, strength):
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("이륜 측면 길이 강도는 0~1 범위입니다.")
    result = points.copy()
    if not strength:
        return result
    x, height, z = points.T * 1000
    width, back = np.abs(x), -z
    root = smooth((width - 66) / 16) * smooth((107 - width) / 13)
    vertical = smooth((height - 779) / 37) * smooth((857 - height) / 15)
    depth = smooth((back + 4) / 28) * smooth((76 - back) / 27)
    shift_mm = 11 + 3 * smooth((height - 822) / 19)
    result[:, 2] -= 0.001 * strength * root * vertical * depth * shift_mm
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.126 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("이륜 측면 길이 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = {
        "stages": [{"reviewId": SOURCE, "sha256": DIGEST}],
        "deformation": stats,
    }
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
