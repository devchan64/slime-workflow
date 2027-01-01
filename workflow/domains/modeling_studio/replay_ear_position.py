"""r27.76의 양쪽 귀와 접합 피부를 같은 깊이장으로 뒤로 옮긴다."""

import hashlib
from functools import partial
import numpy as np
from . import replay_brow, replay_aperture, work_review

SOURCE = "replay-browRipple-r27.76"
DIGEST = "d108f4aabb1478dbd8ea658432cddeede638980636808a878ae64d01308dde9f"
DEPTH_MM = 6.0


def shape(points, depth_mm=DEPTH_MM):
    """안면 중앙과 눈·입을 고정한다. 깊이 방향 가중치의 기울기를 제한해 접힘을 피한다."""
    if type(depth_mm) not in (float, int) or not 0 <= depth_mm <= DEPTH_MM:
        raise ValueError("귀 이동량은 0~6mm로 지정하세요.")
    x, y, z = points.T * 1000
    smooth = replay_aperture.smooth
    side = smooth((abs(x) - 51) / 17)
    height = smooth((y - 763) / 24) * smooth((869 - y) / 30)
    depth = smooth((z + 68) / 36) * smooth((41 - z) / 30)
    result = points.copy()
    result[:, 2] -= 0.001 * side * height * depth * depth_mm
    return result


def from_reviews(root, depth_mm=DEPTH_MM):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.76 미간 검수본이 필요합니다.")
    blob = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("귀 위치 보정의 기준본을 확인하세요.")
    result = replay_brow.build(blob, partial(shape, depth_mm=depth_mm))
    return result, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)], earDepthMm=depth_mm
    )
