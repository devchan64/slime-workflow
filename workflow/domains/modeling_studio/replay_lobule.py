"""r27.72의 귓불 앞뒤 표면을 함께 이동하고 두상 접합 링을 보호한다."""

import hashlib

import numpy as np
from scipy.spatial import cKDTree

from . import replay_brow, replay_concha as ear, work_review
from .replay_aperture import smooth

SOURCE = "replay-mouthCorner-r27.72"
DIGEST = "ee46c1aee3433c694a54900b20982e02da4681e94017e81b8e4f106e66813e7d"
INSET_MM = 2.75
DROP_MM = 1.75
MIRROR = np.array([-1, 1, 1])


def sculpt_side(points, rings):
    """귓불 양면의 가까운 정점은 같은 공간 변위를 받는다. 단위는 m다."""
    x, y, z = points.T * 1000
    weight = (
        smooth((x - 63) / 12)
        * smooth((800 - y) / 11)
        * smooth((y - 766) / 14)
        * smooth((z + 32) / 18)
        * smooth((21 - z) / 14)
        * smooth(rings / 6)
        * np.exp(-(((y - 781) / 9) ** 2))
    )
    result = points.copy()
    result[:, 0] -= 0.001 * weight * INSET_MM
    result[:, 1] -= 0.001 * weight * DROP_MM
    return result


def shape(points):
    left = np.arange(ear.EAR_START, ear.EAR_END)
    distance, right = cKDTree(points).query(points[left] * MIRROR)
    if (
        distance.max() > 1e-7
        or len(np.unique(right)) != len(left)
        or np.any(points[right, 0] <= 0)
    ):
        raise ValueError("귓불의 좌우 대응 정점을 확인하세요.")
    rings = np.arange(len(left)) // ear.RING_SIZE
    result = points.copy()
    fitted = sculpt_side(points[right], rings)
    changed = np.any(fitted != points[right], axis=1)
    result[right[changed]] = fitted[changed]
    result[left[changed]] = fitted[changed] * MIRROR
    return result


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.72 입꼬리 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("r27.72의 귀 정점 배열을 확인하세요.")
    return replay_brow.build(source, shape), dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)]
    )
