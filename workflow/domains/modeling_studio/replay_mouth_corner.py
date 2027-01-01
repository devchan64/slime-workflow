"""r27.70의 입술 중앙과 절개 높이를 고정하고 양쪽 입꼬리 깊이를 조절한다."""

import hashlib
import numpy as np
from . import replay_aperture, replay_brow, work_review

SOURCE = "replay-lashProfile-r27.70"
DIGEST = "0b3aeb9676e55712d4e90abb5a4eba457d51d507fb2f9deae6781e8cd4e8fd20"
DEPTH_MM = 4.0
SPREAD_MM = 0.25


def shape(points):
    """외피와 연결된 구강 내벽까지 같은 연속 변위를 적용한다."""
    x, y, z = points.T * 1000
    distance = abs(y - 769)
    use = (abs(x) < 44) & (distance < 19) & (z > 48)
    lateral = abs(x[use])
    height = distance[use]
    smooth = replay_aperture.smooth
    window = (
        smooth((44 - lateral) / 15)
        * smooth((19 - height) / 10)
        * smooth((z[use] - 48) / 22)
    )
    corner = smooth((lateral - 4) / 21) * np.exp(
        -(((lateral - 23) / 15) ** 2) - (height / 13) ** 2
    )
    weight = window * corner * 0.001
    result = points.copy()
    result[use, 2] -= weight * DEPTH_MM
    result[use, 0] += weight * SPREAD_MM * np.sign(x[use])
    return result


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.70 속눈썹 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("입술과 구강이 연결된 기준본을 확인하세요.")
    return replay_brow.build(source, shape), dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)]
    )
