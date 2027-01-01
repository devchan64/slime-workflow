"""r27.99의 눈 앞머리를 고정 원화 여섯 창에 대칭 정합한다."""

import hashlib
import json
import numpy as np
from . import (
    auricle_fold,
    eye_opening,
    face_motion_review,
    geometry,
    lip_profile,
    replay_lashes,
    replay_lid_fit,
    surface,
    trial_review,
    work_review,
)
from .replay_aperture import smooth

SOURCE = auricle_fold.SOURCE
DIGEST = auricle_fold.DIGEST
STAGE = "innerCornerFit"
STRENGTH = "innerCornerStrength"
# 같은 비중에서 오차가 증가하던 사선의 가까운 눈 경계에 가중치를 더했다.
WEIGHTS = (1.0, 1.0, 2.8, 1.0, 1.0, 1.0)
REGULARIZATION = 30.0
CENTERS = tuple((a, b) for a in (18, 22, 26) for b in (823, 827, 831))


def basis(points, _pivot):
    """피부와 속눈썹을 같이 이동한다. 좌우 반사 시 X 변위의 부호만 바꾼다."""
    x, y, z = points.T * 1000
    u = abs(x)
    fade = (
        smooth((u - 13) / 4)
        * smooth((31 - u) / 6)
        * smooth((y - 815) / 6)
        * smooth((840 - y) / 6)
        * smooth((z - 51) / 10)
        * smooth((77 - z) / 6)
    )
    bumps = np.stack(
        [
            fade * np.exp(-(((u - a) / 4.5) ** 2) - ((y - b) / 4) ** 2)
            for a, b in CENTERS
        ],
        1,
    )
    signs = np.stack([np.sign(x), np.ones_like(x), np.ones_like(x)], 1)
    return (
        bumps[:, None, :, None] * np.eye(3)[None, :, None, :] * signs[:, :, None, None]
    ).reshape(len(x), 3, 3 * len(CENTERS))


def solve(rows):
    if len(rows) != len(eye_opening.CROPS):
        raise ValueError("여섯 눈 경계가 모두 필요합니다.")
    weights = np.repeat(WEIGHTS, [len(b) for _, b in rows])
    matrix = np.vstack([a for a, _ in rows]) * weights[:, None]
    residual = np.concatenate([b for _, b in rows]) * weights
    return np.linalg.solve(
        matrix.T @ matrix + REGULARIZATION * np.eye(matrix.shape[1]),
        -matrix.T @ residual,
    )


def apply_generated(blob, camera, strength):
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("눈 앞머리 강도는 0~1 범위입니다.")
    if (
        hashlib.sha256(blob).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("r27.99 기준본과 카메라를 확인하세요.")
    views = json.loads(camera)
    model = geometry.parse_binary_model(blob, readonly=True)
    parts, pivots = face_motion_review.pose(model, np.zeros(8))
    points, faces = surface.read_part(model, 0)[2:4]
    rows = [
        replay_lid_fit.boundary_equation(
            points, faces, parts, pivots[0], views, i, basis=basis
        )
        for i in range(len(WEIGHTS))
    ]
    coeff = solve(rows)
    delta = basis(points, None) @ coeff * 0.001 * strength
    stats = lip_profile.deformation_report(points, points + delta, faces)
    result = replay_lid_fit.apply_generated(blob, delta) if strength else blob
    report = dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        deformation=stats,
        blinkCheck=replay_lashes.verify_blink(result),
        coefficientsMm=coeff.tolist(),
    )
    report[STRENGTH] = strength
    return result, report


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.99 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL),
        (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes(),
        strength,
    )
