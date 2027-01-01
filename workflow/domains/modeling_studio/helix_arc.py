"""대이륜을 덮는 이륜 상단에 타원형 단면을 만들고 이웃 면과 연결한다."""

import hashlib

import numpy as np
from scipy.spatial import cKDTree

from . import geometry, lip_profile, lobule_join, replay_brow, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-antihelixFairing-r27.125"
DIGEST = "b6c4c63fa0375ea42f8159e3144f0693d1afd88d89e18e8ddfd3aaafedc9b2b6"
STAGE = "helixArc"
STRENGTH = "helixArcStrength"


def shape(points, faces, strength):
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("이륜 곡면 강도는 0~1 범위입니다.")
    if not strength:
        return points.copy()
    x, y, z = points.T * 1000
    width, back = -x, -z
    radius = np.hypot((back - 19) / 16, (y - 825) / 19)
    rim = np.exp(-(((radius - 0.77) / 0.30) ** 2))
    hollow = np.exp(-(((radius - 0.48) / 0.21) ** 2))
    weight = (
        smooth((width - 67) / 12)
        * smooth((y - 822) / 12)
        * smooth((856 - y) / 9)
        * smooth((back + 3) / 10)
        * smooth((29 - back) / 14)
        * smooth((1.45 - radius) / 0.45)
    )
    blend = (
        smooth((width - 67) / 9)
        * smooth((y - 822) / 10)
        * smooth((854 - y) / 10)
        * smooth((back + 2) / 9)
        * smooth((30 - back) / 12)
    )
    front = (
        smooth((width - 85) / 6)
        * smooth((y - 822) / 9)
        * smooth((849 - y) / 9)
        * smooth((back + 2) / 8)
        * smooth((50 - back) / 10)
    )
    ids = np.flatnonzero((weight > 0) | (blend > 0) | (front > 0))
    if not len(ids):
        raise ValueError("이륜 상단 정점을 확인하세요.")
    distance, opposite = cKDTree(points).query(points[ids] * surface.REFLECTION)
    if distance.max() > 1e-8 or len(np.unique(opposite)) != len(ids):
        raise ValueError("이륜 상단의 대칭 정점을 확인하세요.")
    result = points.copy()
    result[:, 0] -= 0.001 * weight * (6 * rim - hollow)
    result[:, 2] += 0.003 * weight * smooth((back + 2) / 15)
    result[:, 1] -= 0.0004 * weight
    average = lobule_join.neighbor_average(faces, len(points), ids)
    for _ in range(12):
        result[ids] += 0.42 * blend[ids, None] * (average @ result - result[ids])
    result[:, 0] -= 0.0008 * front
    result[opposite] = result[ids] * surface.REFLECTION
    return points + strength * (result - points)


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.125 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("이륜 곡면 기준본을 확인하세요.")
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
