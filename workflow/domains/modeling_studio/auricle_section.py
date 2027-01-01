"""r27.116에서 귀의 기울어진 단면을 따라 대이륜과 이개강을 분리한다."""

import hashlib
import json

import numpy as np
from scipy.interpolate import PchipInterpolator

from . import (
    geometry,
    lip_profile,
    replay_brow,
    replay_lashes,
    replay_lid_fit,
    silhouette_guard,
    surface,
    trial_review,
    work_review,
)
from .replay_aperture import smooth

SOURCE = "replay-chinRelief-r27.116"
DIGEST = "fb378b5524c5aebdb2ffa0939e468a48d1147813388087f6749057a8eabaeca7"
STAGE = "auricleSection"
STRENGTH = "auricleSectionStrength"


def relief(points):
    """귓바퀴의 뒤쪽 거리 u와 바깥쪽 깊이 v를 mm로 환산해 구조별 변위를 합친다."""
    x, y, z = points.T * 1000
    u = 0.6 * abs(x) - 0.8 * z
    v = 0.8 * abs(x) + 0.6 * z
    center = PchipInterpolator(
        [796, 802, 810, 816, 822, 827, 836], [56, 64, 68, 68, 64, 59, 61]
    )(y.clip(796, 836))
    ridge = (
        np.exp(-(((u - center) / 4.8) ** 2))
        * smooth((y - 796) / 8)
        * smooth((836 - y) / 8)
    )
    fork = (
        np.exp(-(((y - 822 - 0.55 * (u - 61)) / 3.5) ** 2))
        * smooth((u - 57) / 6)
        * smooth((74 - u) / 7)
    )
    bowl = np.exp(-(((u - 60) / 6.6) ** 2) - ((y - 811) / 8) ** 2)
    groove = np.exp(-(((u - 72) / 3.5) ** 2) - ((y - 815) / 14) ** 2)
    weight = (
        smooth((v - 27) / 18)
        * smooth((u - 46) / 9)
        * smooth((81 - u) / 8)
        * smooth((y - 790) / 8)
        * smooth((841 - y) / 8)
        * smooth((abs(x) - 55) / 10)
    )
    weight[replay_lashes.SOCKET_START :] = 0
    return 0.001 * weight * (4 * (ridge + 0.4 * fork) - 3.5 * bowl - groove)


def shape(points, faces, views, strength):
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("귀 구조 보정 강도는 0~1 범위입니다.")
    adjusted = points.copy()
    delta = strength * relief(points)
    adjusted[:, 0] += 0.96 * np.sign(points[:, 0]) * delta
    adjusted[:, 2] += 0.28 * delta
    return silhouette_guard.protect(
        points, adjusted, faces, views, margin_px=2, fade_px=5
    )


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.116 검수본이 필요합니다.")
    camera = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength, camera
    )


def apply_generated(blob, strength, camera):
    if (
        hashlib.sha256(blob).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("귀 구조 기준본과 카메라를 확인하세요.")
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
