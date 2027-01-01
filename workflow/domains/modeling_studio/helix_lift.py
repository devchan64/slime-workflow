"""r27.126에서 후연 굴곡을 재생하고 앞사선 외곽을 보호하며 상단을 들어 올린다."""

import hashlib
import json
import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates
from scipy.spatial import cKDTree
from . import (
    depth_contours,
    geometry,
    helix_posterior,
    helix_profile,
    lip_profile,
    replay_brow,
    replay_lid_fit,
    surface,
    trial_review,
    work_review,
)
from .replay_aperture import smooth

SOURCE = helix_profile.SOURCE
DIGEST = helix_profile.DIGEST
STAGE = "helixLift"
STRENGTH = "helixLiftStrength"
FRONT, NEAR, BACK, FAR = 0, 1, 4, 7


def margin(points, faces, slot, view, ids):
    mask = depth_contours.rasterize(points, faces, slot, view)[1]
    pixels = depth_contours.project(points, slot, view)[ids, 1::-1]
    return map_coordinates(distance_transform_edt(mask), pixels.T, order=1)


def shield(base, candidate, faces, slot, view):
    """저장 정밀도에서 가림이 바뀐 픽셀의 양쪽 표면을 찾아 대칭으로 변위를 감쇠한다."""
    frames = []
    for points in (base, candidate.astype(np.float32).astype(base.dtype)):
        depth, mask, corners, weights = depth_contours.rasterize(
            points, faces, slot, view
        )
        xyz = np.zeros((*mask.shape, 3))
        xyz[mask] = (points[corners] * weights[:, :, None]).sum(axis=1) * 1000
        frames.append((depth, mask, xyz))
    key = 1 if slot == BACK else 0
    changed = frames[0][key] != frames[1][key]
    if not changed.any():
        return candidate
    centers = np.vstack([xyz[changed & mask] for _, mask, xyz in frames])
    coords = base * 1000
    centers[:, 0] = abs(centers[:, 0])
    coords[:, 0] = abs(coords[:, 0])
    distance = cKDTree(centers).query(coords)[0]
    return base + smooth((distance - 2) / 4)[:, None] * (candidate - base)


def shape(points, faces, views, strength):
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("이륜 상단 강도는 0~1 범위입니다.")
    if not strength:
        return points.copy()
    profile = helix_profile.shape(points, faces, views, 1)
    ids, mirror, shift = helix_posterior.prepare_shift(points, faces, views)
    distance = np.minimum(
        margin(profile, faces, NEAR, views[NEAR], ids),
        margin(profile, faces, FAR, views[FAR], mirror),
    )
    weight = shift * np.exp(-(((points[ids, 1] * 1000 - 839) / 6) ** 2))
    lifted = profile.copy()
    lifted[ids] += weight[:, None] * np.array([-0.1, 0.65, -0.15]) * 0.001
    lifted[ids] = (
        profile[ids]
        + (lifted[ids] - profile[ids]) * smooth((distance - 0.6) / 6)[:, None]
    )
    lifted[mirror] = lifted[ids] * surface.REFLECTION
    base = profile.astype(np.float32).astype(points.dtype)
    for slot in (FRONT, BACK, FAR):
        lifted = shield(base, lifted, faces, slot, views[slot])
    return points + strength * (lifted - points)


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.126 검수본이 필요합니다.")
    camera = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength, camera
    )


def apply_generated(blob, strength, camera):
    if (
        hashlib.sha256(blob).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("이륜 상단 기준본과 카메라를 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, faces, json.loads(camera), strength)
    # GLB에 저장되는 좌표로 기본 법선과 표정 법선을 함께 계산한다.
    adjusted = adjusted.astype(np.float32).astype(points.dtype)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = {
        "stages": [{"reviewId": SOURCE, "sha256": DIGEST}],
        "deformation": stats,
        STRENGTH: strength,
    }
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
