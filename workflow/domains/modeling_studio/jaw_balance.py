"""r27.94의 턱 중앙과 목을 고정하고 턱 양옆의 높이를 정합한다."""

import hashlib
import numpy as np
from . import geometry, lip_profile, replay_brow, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-cheekVolume-r27.94"
DIGEST = "15258624b604f7e2926c40ba4bbdcb18d8dabef89c72acbb05ec58db51ab6e65"
STAGE = "jawBalance"
STRENGTH = "jawBalanceStrength"
# 측면 퇴행이 없는 5시점 조합. 중심선 거리, 앞뒤 좌표, 높이 변위(mm).
CONTROLS = (
    (23, 57, -1.25),
    (33, 48, -0.35),
    (39, 30, 0.2),
    (16, 40, 0.7),
    (26, 28, 0.5),
    (14, 74, 1.4),
)


def shape(points, strength):
    """중앙 3mm는 그대로 두고 양쪽에 같은 폭의 가우시안 가중치를 적용한다."""
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("턱선 강도는 0~1 범위입니다.")
    x, y, z = points.T * 1000
    x = np.abs(x)
    fade = (
        smooth((754 - y) / 13)
        * smooth((y - 718) / 12)
        * smooth((z - 13) / 17)
        * smooth((51 - x) / 11)
        * smooth((x - 3) / 9)
    )
    delta = np.zeros_like(x)
    for lateral, depth, height in CONTROLS:
        near = np.exp(-(((x - lateral) / 11) ** 2))
        far = np.exp(-(((x + lateral) / 11) ** 2))
        peak = 1 + np.exp(-((2 * lateral / 11) ** 2))
        delta += height * np.exp(-(((z - depth) / 13) ** 2)) * (near + far) / peak
    result = points.copy()
    result[:, 1] += strength * fade * delta / 1000
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.94 검수본이 필요합니다.")
    blob = work_review.read_asset(root, item, work_review.MODEL)
    return apply_generated(blob, strength)


def apply_generated(blob, strength):
    """원화 재생성 경로도 등록본과 동일한 기준 메시를 요구한다."""
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("턱선 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(stages=[dict(reviewId=SOURCE, sha256=DIGEST)], deformation=stats)
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
