"""r27.111의 목 상부 폭과 턱 밑 높이를 함께 조정한다."""

import hashlib

import numpy as np
from scipy.spatial import cKDTree

from . import (
    facial_detail,
    geometry,
    lip_profile,
    lobule_join,
    replay_brow,
    replay_lashes,
    surface,
    work_review,
)
from .replay_aperture import smooth

SOURCE = "replay-jawFairing-r27.111"
DIGEST = "bc1f2913363800707a1bb3ce6ef6baac726805b120a51be9b226decd3ab874f6"
STAGE = "jawInset"
STRENGTH = "jawInsetStrength"


def shape(points, faces, strength):
    """외피에 좌우 대칭 변위를 준 뒤 국소 이차 곡면과의 법선 방향 차이만 완화한다."""
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("목 상부 보정 강도는 0~1 범위입니다.")
    result = points.copy()
    if not strength:
        return result
    x, y, z = points.T * 1000
    weight = (
        smooth((y - 725) / 11)
        * smooth((767 - y) / 16)
        * smooth((z + 15) / 15)
        * smooth((47 - z) / 16)
        * smooth((59 - abs(x)) / 12)
        * smooth(abs(x) / 16)
    )
    weight[replay_lashes.SOCKET_START :] = 0
    ids = np.flatnonzero((weight > 0) & (x > 0))
    gap, mirror = cKDTree(points).query(points[ids] * lobule_join.MIRROR)
    if (
        not len(ids)
        or gap.max() > 1e-8
        or len(np.unique(mirror)) != len(ids)
        or np.any(mirror >= replay_lashes.SOCKET_START)
    ):
        raise ValueError("목 상부의 좌우 외피 대응을 확인하세요.")
    step = 0.001 * strength * weight
    result[:, 0] -= (
        2.5
        * step
        * np.sign(x)
        * np.exp(
            -(((abs(x) - 27) / 15) ** 2) - ((y - 741) / 12) ** 2 - ((z - 25) / 16) ** 2
        )
    )
    result[:, 1] -= step * np.exp(
        -(((abs(x) - 32) / 12) ** 2) - ((y - 741) / 11) ** 2 - ((z - 28) / 14) ** 2
    )
    residual, _ = facial_detail.residuals(result, faces, selected=ids)
    normal = surface.calculate_vertex_normals(result, faces)[ids]
    shift = np.clip(np.nan_to_num(residual[ids]), -0.08, 0.08) * step[ids]
    result[ids] += normal * shift[:, None]
    result[mirror] = result[ids] * lobule_join.MIRROR
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.111 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("목 상부 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, faces, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = {
        "stages": [{"reviewId": SOURCE, "sha256": DIGEST}],
        "deformation": stats,
    }
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
