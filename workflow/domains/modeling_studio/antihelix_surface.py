"""r27.122의 대이륜 표면을 조형하면서 뒤사선에 노출된 면을 보호한다."""

import hashlib
import json

import numpy as np
from scipy.spatial.distance import cdist

from . import (
    depth_contours,
    facial_detail,
    geometry,
    lip_profile,
    lobule_join,
    replay_brow,
    replay_lashes,
    replay_lid_fit,
    surface,
    trial_review,
    work_review,
)
from .replay_aperture import smooth

SOURCE = "replay-earSurfaceFit-r27.122"
DIGEST = "9f6ff06b77265a1c00ae6b9d7fb94e71e8e703a65cd719ff7e631a5fa668595a"
STAGE = "antihelixSurface"
STRENGTH = "antihelixSurfaceStrength"
REGION = "antihelix"
REAR_SLOT = 3
ANCHORS = (99999, 101438, 99057, 101925, 98173, 101921, 100475)
# 기준 외피에서 4.8mm 간격으로 선택한 정점의 X·Y·Z 변위(mm).
OFFSETS = (
    (-0.9232, 1.3131, -0.4169, -0.7563, -0.8014, 1.0069, 1.2018),
    (-0.0594, -0.4481, 0.0083, -0.0457, -0.0832, -0.2373, -0.1022),
    (0.1884, -0.1452, -0.1659, -0.2165, -0.3514, 0.0723, 0.3582),
)


def rear_weight(points, faces, view, radius, limit=0.4):
    """후면 카메라를 향하는 정도를 연결된 면에서만 평균한다."""
    probe = depth_contours.project(
        np.vstack((np.zeros(3), np.eye(3) * 0.001)), REAR_SLOT, view
    )
    direction = probe[1:, 2] - probe[0, 2]
    normals = surface.calculate_vertex_normals(points, faces)
    normals[:, 0] *= -np.sign(points[:, 0])
    cosine = normals @ direction
    ids = np.flatnonzero(radius < 2.5)
    average = lobule_join.neighbor_average(faces, len(points), ids)
    for _ in range(4):
        cosine[ids] = 0.5 * (cosine[ids] + average @ cosine)
    return smooth((limit - cosine) / 0.65)


def shape(points, faces, views, strength):
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("대이륜 표면 강도는 0~1 범위입니다.")
    result = points.copy()
    if not strength:
        return result
    xyz = points * 1000
    xyz[:, 0] = abs(xyz[:, 0])
    center, scale = facial_detail.PATCHES[REGION]
    radius = np.linalg.norm((xyz - center) / scale, axis=1)
    radius[replay_lashes.SOCKET_START :] = np.inf
    ids = np.flatnonzero((radius < 1.8) & (xyz[:, 1] > 808))
    weight = rear_weight(points, faces, views[REAR_SLOT], radius)[ids]
    weight *= smooth((1.8 - radius[ids]) / 0.7) * smooth((xyz[ids, 1] - 808) / 6)
    distances = cdist(xyz[ids], xyz[list(ANCHORS)])
    shift = np.exp(-((distances / 5) ** 2)) @ np.array(OFFSETS).T
    shift[:, 0] *= np.sign(points[ids, 0])
    result[ids] += 0.001 * strength * weight[:, None] * shift
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.122 검수본이 필요합니다.")
    camera = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength, camera
    )


def apply_generated(blob, strength, camera):
    if (
        hashlib.sha256(blob).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("대이륜 표면 기준본과 카메라를 확인하세요.")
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
