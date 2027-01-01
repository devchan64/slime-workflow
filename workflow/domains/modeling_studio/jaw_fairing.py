"""r27.109 목 하단을 고정하고 턱 밑의 깊이와 굴곡을 함께 조정한다."""

import hashlib
import numpy as np
from scipy.spatial import cKDTree
from . import (
    geometry,
    jaw_depth_fit,
    lip_profile,
    lobule_join,
    replay_brow,
    replay_lashes,
    surface,
    work_review,
)
from .replay_aperture import smooth

SOURCE = jaw_depth_fit.SOURCE
DIGEST = jaw_depth_fit.DIGEST
STAGE = "jawFairing"
STRENGTH = "jawFairingStrength"


def shape(points, faces, strength):
    """원래 좌우 쌍을 유지하고 깊이 보정 직후의 법선 방향으로만 평활화한다."""
    target = jaw_depth_fit.shape(points, strength)
    if not strength:
        return target
    x, y, z = points.T * 1000
    result = points + 0.95 * (target - points) * smooth((y - 727) / 10)[:, None]
    weight = (
        smooth((y - 725) / 10)
        * smooth((768 - y) / 15)
        * smooth((z - 7) / 15)
        * smooth((57 - z) / 12)
        * smooth((58 - abs(x)) / 10)
    )
    weight[replay_lashes.SOCKET_START:] = 0
    ids = np.flatnonzero((weight > 0) & (x >= 0))
    gap, opposite = cKDTree(points).query(points[ids] * lobule_join.MIRROR)
    if not len(ids) or gap.max() > 1e-8 or len(np.unique(opposite)) != len(ids):
        raise ValueError("턱 아래의 대칭 정점 대응을 확인하세요.")
    average = lobule_join.neighbor_average(faces, len(points), ids)
    normals = surface.calculate_vertex_normals(result, faces)[ids]
    for _ in range(3):
        height = ((average @ result - result[ids]) * normals).sum(axis=1)
        result[ids] += 0.45 * strength * weight[ids, None] * normals * height[:, None]
        result[opposite] = result[ids] * lobule_join.MIRROR
        result[x == 0, 0] = 0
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
    adjusted = shape(points, faces, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        deformation=stats,
    )
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
