"""r27.115 턱밑 외곽에 가까워질수록 표면 잔차 보정을 줄인다."""

import hashlib
import json

import numpy as np
from scipy.spatial import cKDTree

from . import (
    facial_detail,
    geometry,
    lip_profile,
    lobule_join,
    replay_brow,
    replay_lashes,
    replay_lid_fit,
    silhouette_guard,
    surface,
    trial_review,
    work_review,
)
from .replay_aperture import smooth

SOURCE = "replay-chinTransition-r27.115"
DIGEST = "643bddecfcc390966747e07d1f5a564ce633ee096ed88a44bdece09979b5a8f1"
STAGE = "chinRelief"
STRENGTH = "chinReliefStrength"


def shape(points, faces, views, strength):
    """외피 한쪽의 이차 곡면 잔차를 완화하고 반대쪽에 복사한다. 중심선은 고정 평면에 둔다."""
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("턱밑 평활 강도는 0~1 범위입니다.")
    if not strength:
        return points.copy()
    x, y, z = points.T * 1000
    weight = (
        smooth((y - 716) / 12)
        * smooth((753 - y) / 16)
        * smooth((z - 16) / 10)
        * smooth((66 - z) / 12)
        * smooth((22 - abs(x)) / 8)
    )
    weight[replay_lashes.SOCKET_START :] = 0
    ids = np.flatnonzero((weight > 0) & (x >= 0))
    gap, mirror = cKDTree(points).query(points[ids] * lobule_join.MIRROR)
    if (
        not len(ids)
        or gap.max() > 1e-8
        or np.any(mirror >= replay_lashes.SOCKET_START)
        or len(np.unique(mirror)) != len(ids)
    ):
        raise ValueError("턱밑의 대칭 외피를 확인하세요.")
    result = points.copy()
    for _ in range(8):
        errors, _ = facial_detail.residuals(result, faces, selected=ids)
        normals = surface.calculate_vertex_normals(result, faces)
        shift = 0.0008 * weight[ids] * np.nan_to_num(errors[ids])
        result[ids] += normals[ids] * shift[:, None]
        result[mirror] = result[ids] * lobule_join.MIRROR
        result[ids[x[ids] == 0], 0] = 0
    protected = silhouette_guard.protect(
        points, result, faces, views, margin_px=1, fade_px=2
    )
    return points + (protected - points) * (0.9 * strength)


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.115 검수본이 필요합니다.")
    camera = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength, camera
    )


def apply_generated(blob, strength, camera):
    if (
        hashlib.sha256(blob).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("턱밑 기준본과 카메라를 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, faces, json.loads(camera), strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = {
        "stages": [{"reviewId": SOURCE, "sha256": DIGEST}],
        "deformation": stats,
        STRENGTH: strength,
    }
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
