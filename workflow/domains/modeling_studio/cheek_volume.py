"""r27.93의 사선 광대 윤곽을 대칭으로 보강한다."""

import hashlib
import numpy as np
from . import fresh_finished, geometry, lip_profile, replay_brow, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-rearEar-r27.93"
DIGEST = fresh_finished.RESULT_HASH
STAGE = "cheekVolume"
STRENGTH = "cheekStrength"


def shape(points, strength):
    """미터 좌표에서 사선 접선의 중심을 따라 이동한다. 눈꺼풀·코·입·하악은 고정한다."""
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("광대 강도는 0~1 범위입니다.")
    x, y, z = points.T * 1000
    lateral = np.abs(x)
    center = 49 + 0.24 * (y - 788) - 4 * smooth((776 - y) / 18)
    fade = (
        smooth((y - 747) / 23)
        * (1 + 0.68 * smooth((783 - y) / 21))
        * smooth((808 - y) / 13)
        * smooth((lateral - 26) / 15)
        * smooth((z - 29) / 25)
    )
    weight = fade * np.exp(-(((lateral - center) / 18) ** 2))
    result = points.copy()
    result[:, 0] += np.sign(x) * weight * strength * 0.00115
    result[:, 2] += weight * strength * 0.00078
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.93 검수본이 필요합니다.")
    blob = work_review.read_asset(root, item, work_review.MODEL)
    return apply_generated(blob, strength)


def apply_generated(blob, strength):
    """원화 재생성 경로도 등록본과 동일한 기준 메시를 요구한다."""
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("광대 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(stages=[dict(reviewId=SOURCE, sha256=DIGEST)], deformation=stats)
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
