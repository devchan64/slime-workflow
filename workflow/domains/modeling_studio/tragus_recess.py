"""r27.117에서 이주 앞쪽을 좁히고 이개강의 입구를 넓힌다."""

import hashlib
import json

import numpy as np

from . import (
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

SOURCE = "replay-auricleFold-r27.117"
DIGEST = "bdb697a3a5c95bb58757b23575c98e403373daabf25f8ec21787f6b5ca544f55"
STAGE = "tragusRecess"
STRENGTH = "tragusRecessStrength"


def reshape(points, faces, strength):
    """이주 위쪽 홈을 낮추고 앞쪽으로 이동한 외피를 이웃 정점과 연결한다."""
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("이주 보정 강도는 0~1 범위입니다.")
    result = points.copy()
    if not strength:
        return result
    x, y, z = points.T * 1000
    depth = -z
    weight = (
        smooth((abs(x) - 55) / 9)
        * smooth((83 - abs(x)) / 10)
        * smooth((y - 791) / 10)
        * smooth((834 - y) / 8)
        * smooth((depth + 12) / 10)
        * smooth((28 - depth) / 8)
    )
    weight[replay_lashes.SOCKET_START :] = 0
    notch = np.exp(-(((y - 819) / 4) ** 2) - ((depth - 11) / 5) ** 2)
    result[:, 0] -= 0.002 * np.sign(x) * weight * notch
    result[:, 2] += (
        0.005 * weight * np.exp(-(((y - 813) / 12) ** 2) - ((depth - 12) / 12) ** 2)
    )
    ids = np.flatnonzero(weight > 0)
    if not len(ids):
        raise ValueError("이주 외피 정점이 필요합니다.")
    average = lobule_join.neighbor_average(faces, len(points), ids)
    for _ in range(3):
        result[ids] += 0.45 * weight[ids, None] * (average @ result - result[ids])
    return points + strength * (result - points)


def shape(points, faces, views, strength):
    adjusted = reshape(points, faces, strength)
    return silhouette_guard.protect(
        points, adjusted, faces, views, margin_px=2, fade_px=5
    )


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.117 검수본이 필요합니다.")
    camera = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength, camera
    )


def apply_generated(blob, strength, camera):
    if (
        hashlib.sha256(blob).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("이주 기준본과 카메라를 확인하세요.")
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
