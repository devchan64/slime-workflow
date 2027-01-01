"""측면 투영에서 대이륜의 높이와 앞뒤 위치를 보존하고 폭만 바꾼다."""

import hashlib
import json

import numpy as np
from scipy.spatial.distance import cdist

from . import antihelix_surface as ridge
from . import (
    facial_detail,
    geometry,
    lip_profile,
    replay_brow,
    replay_lashes,
    replay_lid_fit,
    surface,
    trial_review,
    work_review,
)
from .replay_aperture import smooth

SOURCE = "replay-antihelixSurface-r27.123"
DIGEST = "dad41ec84359b129d301ae1a875a90471d4f8d72fa686d886a9689ca7d398391"
STAGE = "antihelixWidth"
STRENGTH = "antihelixWidthStrength"
ANCHORS = (
    99519,
    102401,
    99524,
    101924,
    100956,
    98175,
    99521,
    100960,
    98605,
    99994,
    101445,
    100003,
)
# 3.6mm 간격으로 고른 기준점에서 상대 깊이와 법선 잔차를 함께 최적화한 계수(mm).
WIDTH_MM = (
    2.0,
    1.9321,
    -1.6268,
    -0.1537,
    2.0,
    -2.0,
    -2.0,
    -1.9952,
    -0.4433,
    2.0,
    -0.2792,
    -2.0,
)


def shape(points, faces, views, strength):
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("대이륜 폭 강도는 0~1 범위입니다.")
    result = points.copy()
    if not strength:
        return result
    xyz = points * 1000
    xyz[:, 0] = abs(xyz[:, 0])
    center, scale = facial_detail.PATCHES[ridge.REGION]
    radius = np.linalg.norm((xyz - center) / scale, axis=1)
    radius[replay_lashes.SOCKET_START :] = np.inf
    ids = np.flatnonzero((radius < 1.8) & (xyz[:, 1] > 808))
    weight = ridge.rear_weight(
        points, faces, views[ridge.REAR_SLOT], radius, limit=0.25
    )[ids]
    weight *= smooth((1.8 - radius[ids]) / 0.7) * smooth((xyz[ids, 1] - 808) / 6)
    distances = cdist(xyz[ids], xyz[list(ANCHORS)])
    width = np.exp(-((distances / 4.5) ** 2)) @ WIDTH_MM
    result[ids, 0] += 0.001 * strength * weight * width * np.sign(points[ids, 0])
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.123 검수본이 필요합니다.")
    camera = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength, camera
    )


def apply_generated(blob, strength, camera):
    if (
        hashlib.sha256(blob).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("대이륜 폭 기준본과 카메라를 확인하세요.")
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
