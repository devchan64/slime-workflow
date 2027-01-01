"""r27.117에서 측면과 앞사선의 표면 추적 결과를 반영한 대칭 귀 조형."""

import hashlib
import json

import numpy as np

from . import (
    geometry,
    lip_profile,
    replay_brow,
    replay_lashes,
    replay_lid_fit,
    silhouette_guard,
    surface,
    tragus_recess,
    trial_review,
    work_review,
)
from .replay_aperture import smooth

SOURCE = tragus_recess.SOURCE
DIGEST = tragus_recess.DIGEST
STAGE = "earBalance"
TRACK_STAGE = "earSurfaceFit"
TRACK_GRID = (
    (
        (0.385, 2.47375, -1.21175, 0.00025, 0.2485),
        (0.44725, -0.22, -2.625, 3.06775, 1.345),
        (-0.16325, -0.87375, 4.50025, 1.49625, 0.925),
        (0.4125, 0.99775, -2.2395, -4.51175, 1.3015),
        (0.777, 1.42625, -1.40625, 2.322, 2.07475),
    ),
    (
        (-0.32625, -0.47125, 0.6845, -0.223, -0.0875),
        (0.042, -0.6455, -0.343, -1.063, -0.25325),
        (-0.143, 0.22475, 2.3255, -1.18125, -0.9065),
        (-0.775, -0.703, 1.57075, -0.0565, 0.19325),
        (-0.407, -0.95825, -0.50425, 0.17125, 0.2545),
    ),
    (
        (0.12325, 0.437, 0.29325, 0.012, -0.019),
        (0.17525, 0.58175, 0.26675, -0.1665, -0.09675),
        (0.0685, -0.06575, -0.5075, -0.0855, 0.081),
        (0.08975, -0.0245, -0.27575, 0.27675, 0.12125),
        (0.06225, 0.16225, 0.122, 0.059, -0.046),
    ),
)
TARGET_STAGE = "earDepthTarget"
DEPTH_TARGET = 1.0
TARGET_WIDTH = (
    (0.291, 2.521, -0.821, 0.079, 0.235),
    (0.279, -0.269, -2.587, 2.702, 1.276),
    (-0.28, -1.03, 3.962, 1.501, 1.078),
    (0.176, 0.766, -1.892, -4.223, 1.25),
    (0.615, 1.177, -1.423, 2.08, 1.979),
)
TARGET_FORWARD = (
    (-0.274, -0.239, 0.932, -0.156, -0.082),
    (0.092, -0.558, -0.367, -1.01, -0.186),
    (-0.065, 0.124, 1.816, -0.963, -0.586),
    (-0.538, -0.249, 1.456, 0.258, 0.398),
    (-0.294, -0.643, -0.43, 0.212, 0.245),
)
PROFILE_STAGE = "earProfileFit"
# r27.117 한쪽 앞사선·측면·뒤사선의 추적 깊이와 고정 영역 깊이로 적합했다.
PROFILE_OFFSETS = (
    (0.507, 1.698, -0.715, -0.013, 0.100),
    (0.534, -0.296, -1.502, 1.492, 0.344),
    (-0.290, -1.433, 2.982, 0.922, 0.497),
    (0.107, 0.082, -0.402, -2.614, 1.256),
    (0.595, 1.118, -0.706, 0.476, 1.193),
)
ROOT = "tragusRootStrength"
RIDGE = "antihelixRidgeStrength"
# 뒤쪽 거리별 행, 높이별 열. r27.117에서 추정한 좌우 외측 변위(mm).
DEPTHS = (7, 12, 17, 22, 27)
HEIGHTS = (804, 810, 816, 822, 828)
OFFSETS = (
    (-0.221, 0.713, 0.211, -1.461, -0.196),
    (0.242, -0.293, -1.344, 0.119, 0.640),
    (0.059, 0.373, 2.883, 1.636, 0.339),
    (-0.300, 0.525, -0.941, -3.756, 0.809),
    (0.060, 0.652, -0.617, 0.642, 2.564),
)


def control_domain(points):
    x, y, z = points.T * 1000
    d = -z
    weight = (
        smooth((abs(x) - 59) / 9)
        * smooth((91 - abs(x)) / 7)
        * smooth((d - 1) / 7)
        * smooth((33 - d) / 8)
        * smooth((y - 795) / 8)
        * smooth((836 - y) / 8)
    )
    weight[replay_lashes.SOCKET_START :] = 0
    return x, y, d, weight


def kernel(d, y, depth, height):
    return np.exp(-(((d - depth) / 5.5) ** 2) - ((y - height) / 6.5) ** 2)


def reshape(points, root_strength, ridge_strength, *, offsets=OFFSETS):
    """깊이 12~18mm에서 이주와 대이륜의 강도를 부드럽게 연결한다. 위아래와 앞뒤 좌표는 고정한다."""
    for value in (root_strength, ridge_strength):
        if type(value) not in (float, int) or not 0 <= value <= 1:
            raise ValueError("이주와 대이륜 강도는 각각 0~1 범위입니다.")
    x, y, d, weight = control_domain(points)
    ids = np.flatnonzero(weight > 0)
    delta = np.zeros(len(ids))
    blend = smooth((d[ids] - 12) / 6)
    strength = root_strength + (ridge_strength - root_strength) * blend
    for depth, row in zip(DEPTHS, offsets, strict=True):
        for height, offset in zip(HEIGHTS, row, strict=True):
            delta += strength * offset * kernel(d[ids], y[ids], depth, height)
    result = points.copy()
    result[ids, 0] += 0.001 * np.sign(x[ids]) * weight[ids] * delta
    return result


def from_tracks(root, root_strength=1.0, ridge_strength=1.0):
    width, forward, height = TRACK_GRID
    return from_reviews(
        root,
        root_strength,
        ridge_strength,
        offsets=width,
        forward=forward,
        height=height,
    )


def from_target(root, root_strength=1.0, ridge_strength=1.0):
    return from_reviews(
        root,
        root_strength,
        ridge_strength,
        offsets=TARGET_WIDTH,
        forward=TARGET_FORWARD,
    )


def from_profile(root, root_strength=1.0, ridge_strength=1.0):
    return from_reviews(root, root_strength, ridge_strength, offsets=PROFILE_OFFSETS)


def from_reviews(
    root,
    root_strength=1.0,
    ridge_strength=1.0,
    *,
    offsets=OFFSETS,
    forward=None,
    height=None,
):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.117 검수본이 필요합니다.")
    camera = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL),
        camera,
        root_strength,
        ridge_strength,
        offsets=offsets,
        forward=forward,
        height=height,
    )


def apply_generated(
    blob,
    camera,
    root_strength,
    ridge_strength,
    *,
    offsets=OFFSETS,
    forward=None,
    height=None,
):
    if (
        hashlib.sha256(blob).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("귀 조형 기준본과 카메라를 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    candidate = reshape(points, root_strength, ridge_strength, offsets=offsets)
    if forward is not None:
        # 좌우 방향의 변위를 앞뒤 축으로 옮길 때 반사 부호를 제거한다.
        shift = (
            reshape(points, root_strength, ridge_strength, offsets=forward)[:, 0]
            - points[:, 0]
        )
        candidate[:, 2] += np.sign(points[:, 0]) * shift
    if height is not None:
        # 이주 아래의 귀 뿌리는 고정하고 9mm에 걸쳐 변위를 연결한다.
        vertical = (
            reshape(points, root_strength, ridge_strength, offsets=height)[:, 0]
            - points[:, 0]
        )
        candidate[:, 1] += np.sign(points[:, 0]) * vertical
        fade = smooth((points[:, 1] * 1000 - 803) / 9)
        candidate = points + (candidate - points) * fade[:, None]
    adjusted = silhouette_guard.protect(
        points,
        candidate,
        faces,
        json.loads(camera),
        margin_px=2,
        fade_px=5,
    )
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = {
        "stages": [{"reviewId": SOURCE, "sha256": DIGEST}],
        "deformation": stats,
        ROOT: root_strength,
        RIDGE: ridge_strength,
    }
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
