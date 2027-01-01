"""r27.109 턱 아래와 목 앞쪽의 깊이를 양측 대칭으로 조정한다."""

import hashlib
import numpy as np
from . import (
    geometry,
    lip_profile,
    replay_brow,
    replay_lashes,
    surface,
    work_review,
)
from .replay_aperture import smooth

STAGE = "jawDepthFit"
SOURCE = "replay-helixCrown-r27.109"
STRENGTH = "jawDepthFitStrength"


DIGEST = "585bf6fc9d2c37f38c2815523c83bc2d9745fe688e5459691b749a591e32141a"


def shape(points, strength):
    """턱끝과 목 절단면을 고정하고 좌우 가우스 합으로 중앙의 기울기를 보존한다."""
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("턱 아래 깊이 강도는 0~1 범위입니다.")
    result = points.copy()
    x, y, z = points[: replay_lashes.SOCKET_START].T * 1000
    window = (
        smooth((y - 714) / 17)
        * smooth((765 - y) / 19)
        * smooth((z - 12) / 11)
        * smooth((53 - z) / 11)
        * smooth((57 - abs(x)) / 10)
    )
    inner = (
        np.exp(-(((x - 20) / 16) ** 2)) + np.exp(-(((x + 20) / 16) ** 2))
    ) * np.exp(-(((z - 31) / 13) ** 2))
    outer = np.exp(-(((abs(x) - 41) / 10) ** 2) - ((z - 23) / 10) ** 2)
    result[: len(x), 2] += 0.001 * strength * window * (5 * inner - outer)
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.109 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("턱 아래 조형 기준본을 확인하세요.")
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
