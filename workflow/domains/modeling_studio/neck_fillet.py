"""r27.102의 턱밑 오목면과 귀밑 하악각을 함께 조정한다."""

import hashlib
import numpy as np
from scipy.spatial import cKDTree
from . import geometry, lip_profile, replay_brow, replay_lashes, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-jawTransition-r27.102"
DIGEST = "9853cfca18cdab6522e2d1ae4763480fc03942e3a40335857baab31838a5c4b7"
STAGE = "neckFillet"
STRENGTH = "neckFilletStrength"


def neck_shift(points, faces):
    """외피 이웃의 중심까지 법선 방향 거리만 반영한다. 반대 방향의 면은 제외한다."""
    skin = points[: replay_lashes.SOCKET_START]
    x, y, z = skin.T * 1000
    ids = np.flatnonzero((x >= 0) & (x < 36) & (abs(y - 735) < 21) & (abs(z - 31) < 19))
    if not len(ids) or len(skin) < 280:
        raise ValueError("턱밑 외피 표본이 부족합니다.")
    normals = surface.calculate_vertex_normals(points, faces)
    tree = cKDTree(skin * 1000)
    distance, near = tree.query(skin[ids] * 1000, k=280)
    alignment = (normals[ids, None] * normals[near]).sum(2)
    weights = np.exp(-((distance / 5) ** 2)) * smooth((alignment + 0.2) / 0.8)
    delta = ((skin[near] - skin[ids, None]) * weights[:, :, None]).sum(1) / weights.sum(
        1
    )[:, None]
    height = (delta * normals[ids]).sum(1)
    fade = (
        np.exp(-(((y[ids] - 735) / 9) ** 2) - ((z[ids] - 30) / 9) ** 2)
        * smooth((35 - x[ids]) / 11)
        * smooth((44 - z[ids]) / 7)
        * smooth((y[ids] - 714) / 8)
        * smooth((756 - y[ids]) / 10)
        * smooth((z[ids] - 12) / 8)
    )
    gap, opposite = tree.query(skin[ids] * [-1000, 1000, 1000])
    if gap.max() > 1e-5 or len(np.unique(opposite)) != len(ids):
        raise ValueError("턱밑 좌우 정점 대응이 일치하지 않습니다.")
    shift = np.zeros_like(points)
    shift[ids] = normals[ids] * (height * fade)[:, None]
    shift[opposite] = shift[ids] * [-1, 1, 1]
    shift[points[:, 0] == 0, 0] = 0
    return shift


def shape(points, faces, strength):
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("턱밑 보정 강도는 0~1 범위입니다.")
    if not strength:
        return points.copy()
    shift = 1.5 * neck_shift(points, faces)
    x, y, z = points[: replay_lashes.SOCKET_START].T * 1000
    ear = (
        np.exp(-(((abs(x) - 60) / 6) ** 2) - ((y - 777) / 6) ** 2 - ((z - 2) / 9) ** 2)
        * smooth((794 - y) / 9)
        * smooth((abs(x) - 40) / 8)
    )
    angle = (
        np.exp(
            -(((abs(x) - 45) / 6) ** 2) - ((y - 750) / 12) ** 2 - ((z - 17) / 8) ** 2
        )
        * smooth((abs(x) - 20) / 10)
        * smooth((780 - y) / 10)
    )
    shift[: len(x), 1] += 0.0001 * ear - 0.00008 * angle
    return points + strength * shift


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.102 검수본이 필요합니다.")
    blob = work_review.read_asset(root, item, work_review.MODEL)
    return apply_generated(blob, strength)


def apply_generated(blob, strength):
    """원화 재생성 경로도 등록본과 동일한 기준 메시를 요구한다."""
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("턱밑 보정 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, faces, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(stages=[dict(reviewId=SOURCE, sha256=DIGEST)], deformation=stats)
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
