"""이륜의 측면 길이와 뒤사선 깊이를 함께 맞춘 91개 국소 제어점을 재생한다."""

import hashlib
import json

from . import (
    geometry,
    helix_balance,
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
STAGE = "helixProfile"
STRENGTH = "helixProfileStrength"
SECTIONS = ((76, 27), (80, 31), (84, 34), (88, 35), (92, 34), (85, 24), (89, 29))
ANCHORS = tuple(
    (width, height, back) for height in range(796, 846, 4) for width, back in SECTIONS
)
# 65행 후연의 16·32행 폭 함몰과 인접 면 굴곡, 뒤사선 가림을 함께 제한한 계수.
COEFFICIENTS = (
    (-0.35, -0.5),
    (-0.35, -0.5),
    (-0.35, 1.92541),
    (-0.33491, 0.36127),
    (-0.12025, 0.79499),
    (-0.11913, 0.42933),
    (-0.35, 1.84791),
    (-0.35, 0.00657),
    (-0.35, -0.16294),
    (-0.35, 1.63882),
    (-0.35, 0.16834),
    (-0.00711, 1.20869),
    (-0.07886, 0.55124),
    (-0.34071, 1.70768),
    (0.11754, 0.92634),
    (-0.35, 0.05754),
    (-0.29286, 1.26132),
    (-0.35, -0.00709),
    (0.11322, 1.58471),
    (-0.0407, 0.64934),
    (-0.31077, 1.52193),
    (0.55415, 1.67706),
    (-0.35, 0.10352),
    (-0.11304, 0.78954),
    (-0.28021, -0.00459),
    (0.24519, 1.8819),
    (-0.01431, 0.70252),
    (-0.23382, 1.36268),
    (0.6, 1.97373),
    (-0.18254, 0.04103),
    (0.15271, 0.24952),
    (-0.06929, 0.2019),
    (0.38418, 2.0),
    (-0.01119, 0.71152),
    (-0.09575, 1.32741),
    (0.50445, 1.95041),
    (0.03826, 0.03954),
    (0.40595, -0.21415),
    (0.26826, 0.28816),
    (0.51449, 2.0),
    (-0.03681, 0.68906),
    (0.08702, 1.35096),
    (0.14871, 1.75011),
    (0.08645, 0.20915),
    (0.57515, -0.07791),
    (0.579, 0.11425),
    (0.6, 2.0),
    (-0.08757, 0.66435),
    (0.27219, 1.38312),
    (-0.19711, 1.40808),
    (0.01039, 0.38027),
    (0.50223, 0.41077),
    (0.6, -0.03548),
    (0.6, 2.0),
    (-0.15729, 0.66744),
    (0.39072, 1.43154),
    (-0.35, 1.04781),
    (-0.0241, 0.50998),
    (0.21439, 0.73207),
    (0.6, 0.34826),
    (0.6, 2.0),
    (-0.23821, 0.71303),
    (0.39963, 1.58266),
    (-0.35, 0.94032),
    (-0.06534, 0.85186),
    (-0.01808, 0.94568),
    (0.48502, 1.03659),
    (0.6, 2.0),
    (-0.3153, 0.79096),
    (0.34599, 1.8179),
    (-0.21896, 1.09782),
    (-0.29613, 1.22052),
    (-0.19564, 1.40926),
    (0.37699, 1.69521),
    (0.57783, 1.97442),
    (-0.35, 0.86542),
    (0.28782, 2.0),
    (-0.00754, 1.2823),
    (-0.35, 1.32902),
    (-0.31583, 1.82402),
    (0.30368, 1.99997),
    (0.52317, 1.81846),
    (-0.35, 0.89839),
    (0.2008, 2.0),
    (0.23177, 1.43785),
    (-0.35, 1.34175),
    (-0.35, 2.0),
    (0.22708, 2.0),
    (0.44901, 1.59068),
    (-0.35, 0.90049),
    (0.09896, 2.0),
)


def shape(points, faces, views, strength):
    return helix_balance.shape_with_controls(
        points, faces, views, strength, ANCHORS, COEFFICIENTS, 4.5
    )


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
        raise ValueError("이륜 후연 굴곡 기준본과 카메라를 확인하세요.")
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
