"""r27.112의 대이륜 주행과 분기, 이개강을 세 구조선으로 조형한다."""

import hashlib
import json

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.spatial import cKDTree

from . import (
    geometry,
    lip_profile,
    lobule_join,
    replay_brow,
    replay_lashes,
    silhouette_guard,
    surface,
    trial_review,
    work_review,
)
from .replay_aperture import smooth

SOURCE = "replay-jawInset-r27.112"
DIGEST = "c5ede6d7728233daf6096f9052af095c83093a3b54dd02f2d2af5399d93f3ae1"
STAGE = "antihelixArch"
STRENGTH = "antihelixArchStrength"
# 월드 높이와 뒤쪽 거리(mm). 원화의 양 측면과 앞사선에서 읽은 주행을 근사한다.
STEM = (
    (798, 16),
    (804, 24),
    (810, 29),
    (816, 30),
    (821, 27),
    (825, 23),
    (829, 21),
    (837, 24),
)
FORK = ((818, 27), (824, 24), (827, 19), (831, 17))
BOWL = ((801, 15), (806, 19), (812, 22), (816, 22), (820, 18), (824, 14))


def band(y, depth, path, width):
    heights, offsets = np.array(path).T
    center = PchipInterpolator(heights, offsets)(y.clip(heights[0], heights[-1]))
    return (
        np.exp(-(((depth - center) / width) ** 2))
        * smooth((y - heights[0]) / 5)
        * smooth((heights[-1] - y) / 5)
    )


def shape(points, faces, strength):
    """귀 외피를 앞과 바깥으로 이동하고 같은 면의 이웃만 평활화한다."""
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("대이륜 강도는 0~1 범위입니다.")
    result = points.copy()
    if not strength:
        return result
    x, y, z = points.T * 1000
    depth = -z
    u = abs(x)
    window = (
        smooth((u - 58) / 13)
        * smooth((94 - u) / 14)
        * smooth((depth - 4) / 9)
        * smooth((38 - depth) / 10)
    )
    window[replay_lashes.SOCKET_START :] = 0
    ridge = band(y, depth, STEM, 3.6) + 0.42 * band(y, depth, FORK, 4)
    delta = 0.001 * strength * window * (4 * ridge - 2 * band(y, depth, BOWL, 5.6))
    result[:, 0] += 0.8 * np.sign(x) * delta
    result[:, 2] += 0.6 * delta
    fade = (
        smooth((x - 62) / 10)
        * smooth((94 - x) / 8)
        * smooth((depth - 1) / 12)
        * smooth((39 - depth) / 8)
        * smooth((y - 794) / 10)
        * smooth((843 - y) / 10)
    )
    fade[replay_lashes.SOCKET_START :] = 0
    ids = np.flatnonzero(fade > 0)
    gap, mirror = cKDTree(points).query(points[ids] * lobule_join.MIRROR)
    if (
        not len(ids)
        or gap.max() > 1e-8
        or len(np.unique(mirror)) != len(ids)
        or np.any(mirror >= replay_lashes.SOCKET_START)
    ):
        raise ValueError("대이륜 좌우 대응을 확인하세요.")
    average = lobule_join.neighbor_average(faces, len(points), ids)
    for _ in range(4):
        result[ids] += (
            0.4 * strength * fade[ids, None] * (average @ result - result[ids])
        )
    result[mirror] = result[ids] * lobule_join.MIRROR
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.112 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL),
        strength,
        json.loads((root / trial_review.INPUTS / trial_review.VIEWS).read_text()),
    )


def apply_generated(blob, strength, views):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("대이륜 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, faces, strength)
    adjusted = silhouette_guard.protect(points, adjusted, faces, views)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = {
        "stages": [{"reviewId": SOURCE, "sha256": DIGEST}],
        "deformation": stats,
    }
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
