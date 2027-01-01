"""r27.108 이륜 상단과 뒤 테두리를 정리하고 이개강 중앙을 보존한다."""

import hashlib
import numpy as np
from scipy.spatial import cKDTree
from . import (
    fresh_landmarks,
    geometry,
    lip_profile,
    lobule_join,
    replay_brow,
    surface,
    work_review,
)
from .replay_aperture import smooth

STAGE = "helixCrown"
SOURCE = "replay-earLandmarks-r27.108"
STRENGTH = "helixCrownStrength"
DIGEST = fresh_landmarks.RESULT_HASH


def shape(points, faces, strength):
    """연결된 이웃만 평균하고, 반대편은 수정 전 좌표로 찾은 대칭 정점에 복사한다."""
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("이륜 상단 보정 강도는 0~1 범위입니다.")
    if not strength:
        return points.copy()
    x, y, z = points.T * 1000
    u = abs(x)
    fade = 1 - (1 - smooth((u - 81) / 7)) * (1 - smooth((y - 823) / 10))
    back = (
        fade
        * smooth((u - 71) / 10)
        * smooth((97 - u) / 11)
        * smooth((y - 791) / 20)
        * smooth((852 - y) / 12)
        * smooth((-z - 11) / 19)
    )
    top = (
        fade
        * np.exp(-(((y - 839) / 10) ** 2))
        * smooth((u - 70) / 10)
        * smooth((95 - u) / 10)
        * smooth((-z - 5) / 10)
    )
    weight = (
        fade
        * smooth((x - 69) / 11)
        * smooth((y - 800) / 18)
        * smooth((854 - y) / 10)
        * smooth((-z - 2) / 12)
        * smooth((z + 52) / 12)
    )
    ids = np.flatnonzero(weight > 0)
    distance, opposite = cKDTree(points).query(points[ids] * lobule_join.MIRROR)
    if not len(ids) or distance.max() > 1e-8 or len(np.unique(opposite)) != len(ids):
        raise ValueError("이륜 상단의 좌우 정점 대응을 확인하세요.")
    average = lobule_join.neighbor_average(faces, len(points), ids)
    result = points.copy()
    result[:, 2] -= 0.001 * back
    result[:, 1] += 0.0015 * top
    for _ in range(10):
        result[ids] += 0.45 * weight[ids, None] * (average @ result - result[ids])
    result[opposite] = result[ids] * lobule_join.MIRROR
    return points + strength * (result - points)


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.108 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("이륜 상단 조형 기준본을 확인하세요.")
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
