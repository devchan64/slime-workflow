"""r27.96의 윗눈꺼풀 중앙과 안쪽 눈구석을 대칭으로 조형한다."""

import hashlib
import numpy as np
from . import geometry, replay_lashes, replay_lid_fit, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-socketTone-r27.96"
DIGEST = "3a7eae8c5bf9248c181224303aa7267f33ce0ab760143cf1d77c816d1d95bd5d"
STAGE = "lidCrown"
STRENGTH = "lidCrownStrength"


def displacement(points, strength):
    """열린 눈에서만 적용할 변위(m)를 구한다. 코와 눈썹은 영역에서 제외한다."""
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("윗눈꺼풀 강도는 0~1 범위입니다.")
    x, y, z = points.T * 1000
    lateral = abs(x)
    fade = (
        smooth((z - 54) / 10)
        * smooth((78 - z) / 8)
        * smooth((849 - y) / 8)
        * smooth((y - 815) / 7)
        * smooth((lateral - 13) / 6)
        * smooth((61 - lateral) / 6)
    )
    crown = np.exp(-(((lateral - 29) / 7) ** 2) - ((y - 837) / 6) ** 2)
    corner = np.exp(-(((lateral - 20) / 4.5) ** 2) - ((y - 826) / 5) ** 2)
    return (
        0.001
        * strength
        * fade[:, None]
        * np.column_stack(
            [-0.38 * np.sign(x) * corner, 0.38 * crown + 0.22 * corner, -0.114 * crown]
        )
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("윗눈꺼풀 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    points = surface.read_part(model, 0)[2]
    delta = displacement(points, strength)
    result = replay_lid_fit.apply_generated(blob, delta) if strength else blob
    report = dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=replay_lashes.verify_blink(result),
    )
    report[STRENGTH] = strength
    return result, report


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.96 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )
