"""r27.101 귀 뿌리에서 하악각과 목까지 넓은 피부 굴곡을 정리한다."""

import hashlib
import numpy as np
from scipy.spatial import cKDTree
from . import facial_detail, geometry, lip_profile, replay_brow, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-innerCornerFit-r27.101"
DIGEST = "72fc82d7df6d2d2520760e2a0d09078c4a9190c0b5504f08a2c185171d53faf5"
STAGE = "jawTransition"
STRENGTH = "transitionStrength"


def shape(points, faces, strength):
    """7mm 범위의 곡면 잔차를 법선 방향으로 보정한다. 귀 아래는 면 압축을 제한한다."""
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("하악 연결 강도는 0~1 범위입니다.")
    if not strength:
        return points.copy()
    xyz = points * 1000
    x, y, z = xyz.T
    fade = (
        smooth((y - 714) / 12)
        * smooth((803 - y) / 17)
        * smooth((z + 43) / 14)
        * smooth((48 - z) / 15)
        * smooth((x - 6) / 14)
        * smooth((76 - x) / 11)
    )
    ids = np.flatnonzero(fade[: facial_detail.lash.SOCKET_START] > 0)
    if not len(ids):
        raise ValueError("하악 외피 범위를 확인하세요.")
    errors, _ = facial_detail.residuals(
        points,
        faces,
        selected=ids,
        neighbors=380,
        radius_mm=7,
        normal_limits=(0.42, 0.5),
    )
    errors = np.clip(errors[ids], -0.65, 0.65)
    if not np.isfinite(errors).all():
        raise ValueError("하악 외피의 이웃 표본이 부족합니다.")
    normals = surface.calculate_vertex_normals(points, faces)[ids]
    dist, near = cKDTree(xyz[ids]).query(xyz[ids], k=16)
    weights = np.exp(-((dist / 1.2) ** 2)) * smooth(
        ((normals[near] * normals[:, None]).sum(2) - 0.4) / 0.5
    )
    filtered = (errors[near] * weights).sum(1) / weights.sum(1)
    shift = np.zeros_like(points)
    shift[ids] = (
        normals * (0.3 * errors + 0.7 * filtered)[:, None] * fade[ids, None] / 1000
    )
    dist, opp = cKDTree(xyz).query(xyz[ids] * [-1, 1, 1])
    if dist.max() > 1e-5 or len(np.unique(opp)) != len(ids):
        raise ValueError("하악의 반사 대응이 일치하지 않습니다.")
    shift[opp] = shift[ids] * [-1, 1, 1]
    shift *= (0.85 - 0.49 * smooth((y - 767) / 13))[:, None]
    angle = np.exp(
        -(((abs(x) - 42) / 8) ** 2) - ((y - 750) / 12) ** 2 - ((z - 22) / 10) ** 2
    )
    shift[:, 1] -= 0.0003 * angle * smooth((abs(x) - 20) / 10) * smooth((780 - y) / 10)
    shift[facial_detail.lash.SOCKET_START :] = 0
    return points + strength * shift


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.101 검수본이 필요합니다.")
    blob = work_review.read_asset(root, item, work_review.MODEL)
    return apply_generated(blob, strength)


def apply_generated(blob, strength):
    """원화 재생성 경로도 등록본과 동일한 기준 메시를 요구한다."""
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("하악 연결 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, faces, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(stages=[dict(reviewId=SOURCE, sha256=DIGEST)], deformation=stats)
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
