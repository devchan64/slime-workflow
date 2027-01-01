"""귀 뿌리와 이륜을 보존하고 사이의 뒤쪽 표면만 국소 평면에 접근시킨다."""

import hashlib
import numpy as np
from scipy.spatial import cKDTree
from . import geometry, lip_profile, replay_brow, surface, work_review
from .replay_aperture import smooth

SOURCE = "replay-freshEarRelief-r27.92"
DIGEST = "a33a0e8346640e708a9c67219416cbcb5022be9160054daf70891a7f1ece932a"
STAGE = "rearEar"
STRENGTH = "rearSmoothing"
NEIGHBORS = 60


def fit_depth(points):
    """mm 단위의 귀 뒷면에서 경사를 보존한 채 이웃 평면까지의 Z 변위를 계산한다."""
    x, y, z = points.T
    if len(points) < NEIGHBORS:
        raise ValueError("귀 뒤쪽 단면 표본이 부족합니다.")
    local = points[:, :2] / [3, 1.8]
    distance, neighbors = cKDTree(local).query(local, k=NEIGHBORS)
    dz = z[neighbors] - z[:, None]
    weights = np.exp(-(distance**2) / 2) * np.exp(-((dz / 6) ** 2))
    basis = np.stack(
        (np.ones_like(weights), x[neighbors] - x[:, None], y[neighbors] - y[:, None]),
        axis=2,
    )
    weighted = (basis * weights[:, :, None]).transpose(0, 2, 1)
    return np.linalg.solve(
        weighted @ basis + 1e-8 * np.eye(3), weighted @ dz[:, :, None]
    )[:, 0, 0]


def shape(points, faces, strength):
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("귀 뒤쪽 평활 강도는 0~1 범위입니다.")
    xyz = points * 1000
    normals = surface.calculate_vertex_normals(points, faces)
    x, y, z = xyz.T
    ids = np.flatnonzero(
        (x > 67)
        & (x < 92)
        & (y > 792)
        & (y < 845)
        & (z < -23)
        & (normals[:, 2] < -0.25)
    )
    patch = xyz[ids]
    displacement = fit_depth(patch)
    distance, opposite = cKDTree(xyz).query(patch * [-1, 1, 1])
    if distance.max() > 1e-5 or len(np.unique(opposite)) != len(ids):
        raise ValueError("귀 뒤쪽 좌우 대응이 일치하지 않습니다.")
    x, y, z = patch.T
    fade = (
        smooth((x - 72.5) / 3)
        * smooth((88 - x) / 4)
        * smooth((y - 798) / 9)
        * smooth((837 - y) / 8)
        * smooth((-z - 24) / 5)
    )
    delta = fade * displacement / 1000 * strength
    result = points.copy()
    result[ids, 2] += delta
    result[opposite, 2] += delta
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.92 검수본이 필요합니다.")
    blob = work_review.read_asset(root, item, work_review.MODEL)
    return apply_generated(blob, strength)


def apply_generated(blob, strength):
    """등록본과 원화 재생성본에 동일한 입력 해시 검사와 조형을 적용한다."""
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("귀 뒤쪽 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, faces, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(stages=[dict(reviewId=SOURCE, sha256=DIGEST)], deformation=stats)
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
