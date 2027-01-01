"""이륜의 측면 길이와 뒤사선 깊이를 함께 맞춘 32개 국소 제어점을 재생한다."""

import hashlib
import json

import numpy as np
from scipy.spatial.distance import cdist

from . import (
    geometry,
    helix_posterior,
    lip_profile,
    replay_brow,
    replay_lid_fit,
    surface,
    trial_review,
    work_review,
)

SOURCE = helix_posterior.SOURCE
DIGEST = helix_posterior.DIGEST
STAGE = "helixBalance"
STRENGTH = "helixBalanceStrength"
SECTIONS = ((78, 30), (84, 33), (90, 34), (85, 23))
ANCHORS = tuple(
    (width, height, back) for height in range(800, 846, 6) for width, back in SECTIONS
)
# 각 높이에서 위 순서대로 폭 안쪽과 뒤쪽 이동량에 곱하는 무차원 계수.
COEFFICIENTS = (
    (-0.06407, 0.08255),
    (-0.19204, 1.1),
    (-0.01522, 1.1),
    (-0.01099, 0.32144),
    (0.00579, 0.11554),
    (-0.17232, 1.1),
    (-0.07002, 1.1),
    (-0.00576, 0.20557),
    (-0.17024, 0.07794),
    (0.45, -0.21049),
    (0.31285, 1.1),
    (0.06216, 0.07575),
    (0.1701, 0.59871),
    (0.45, -0.32),
    (0.45, 0.9996),
    (0.12626, -0.03463),
    (-0.24, 1.1),
    (0.45, -0.08047),
    (0.45, 1.1),
    (0.08138, 0.03024),
    (-0.24, 1.1),
    (0.37484, 1.1),
    (0.45, 1.1),
    (-0.24, 0.12244),
    (-0.24, 0.92423),
    (-0.24, 1.1),
    (0.45, 1.1),
    (-0.24, 0.49668),
    (-0.24, 0.18538),
    (-0.24, 0.37887),
    (0.45, 0.6198),
    (-0.24, 0.80726),
)


def shape(points, faces, views, strength):
    return shape_with_controls(
        points, faces, views, strength, ANCHORS, COEFFICIENTS, 5.5
    )


def shape_with_controls(
    points, faces, views, strength, anchors, coefficients, radius_mm
):
    """기준본에서 가시 정점을 고정한 후 제어점의 좌우·앞뒤 변위만 보간한다."""
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("이륜 후연 균형 강도는 0~1 범위입니다.")
    result = points.copy()
    if not strength:
        return result
    ids, mirror, shift = helix_posterior.prepare_shift(points, faces, views)
    coords = points[ids] * [-1000, 1000, -1000]
    basis = np.exp(-((cdist(coords, anchors) / radius_mm) ** 2))
    basis *= shift[:, None] / (basis.sum(1)[:, None] + 0.01)
    inward, back = (basis @ coefficients).T
    result[ids, 0] += 0.001 * strength * inward
    result[ids, 2] -= 0.001 * strength * back
    result[mirror] = result[ids] * surface.REFLECTION
    return result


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
        raise ValueError("이륜 후연 균형 기준본과 카메라를 확인하세요.")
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
