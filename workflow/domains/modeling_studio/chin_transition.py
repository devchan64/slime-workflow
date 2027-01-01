"""r27.114의 중앙 턱밑에서 목과 만나는 곡률을 조정한다."""

import hashlib

import numpy as np

from . import (
    fresh_consensus,
    geometry,
    lip_profile,
    replay_brow,
    replay_lashes,
    surface,
    work_review,
)
from .replay_aperture import smooth

SOURCE = "replay-earConsensus-r27.114"
DIGEST = fresh_consensus.RESULT_HASH
STAGE = "chinTransition"
STRENGTH = "chinTransitionStrength"


def shape(points, strength):
    """중앙에서 좌우 12mm 안의 외피만 옮긴다. 내부 구강과 턱끝은 고정한다."""
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("턱밑 보정 강도는 0~1 범위입니다.")
    result = points.copy()
    skin = result[: replay_lashes.SOCKET_START]
    x, y, z = skin.T * 1000
    weight = (
        smooth((y - 720) / 10)
        * smooth((752 - y) / 13)
        * smooth((z - 17) / 10)
        * smooth((64 - z) / 14)
        * smooth((12 - abs(x)) / 12)
    )
    lift = 2.6 * np.exp(-(((z - 32) / 6) ** 2)) - 0.5 * np.exp(-(((z - 45) / 10) ** 2))
    skin[:, 1] += 0.001 * strength * weight * lift
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.114 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("턱밑 조형 기준본을 확인하세요.")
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
