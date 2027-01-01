"""양쪽 사선의 깊이 기울기를 기준으로 목 앞쪽을 대칭 보정한다."""

import hashlib
import numpy as np
from . import (
    fresh_detail,
    geometry,
    lip_profile,
    replay_brow,
    replay_lashes,
    surface,
    work_review,
)
from .replay_aperture import smooth

STAGE = "neckProfile"
SOURCE = "replay-neckFillet-r27.103"
STRENGTH = "neckProfileStrength"


def shape(points, strength):
    """양쪽 가우스를 합쳐 중앙의 기울기를 0으로 유지하고 목 절단면과 턱끝은 고정한다."""
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("목 앞면 강도는 0~1 범위입니다.")
    result = points.copy()
    x, y, z = points[: replay_lashes.SOCKET_START].T * 1000
    width = np.exp(-(((x - 15) / 11) ** 2)) + np.exp(-(((x + 15) / 11) ** 2))
    weight = (
        width
        * np.exp(-(((y - 727) / 6) ** 2) - ((z - 27) / 10) ** 2)
        * smooth((y - 714) / 7)
        * smooth((750 - y) / 8)
        * smooth((37 - abs(x)) / 10)
        * smooth((46 - z) / 9)
        * smooth((z - 4) / 10)
    )
    result[: len(x), 2] += 0.0005 * strength * weight
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.103 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != fresh_detail.RESULT_HASH:
        raise ValueError("목 앞면 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(
        stages=[dict(reviewId=SOURCE, sha256=fresh_detail.RESULT_HASH)],
        deformation=stats,
    )
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
