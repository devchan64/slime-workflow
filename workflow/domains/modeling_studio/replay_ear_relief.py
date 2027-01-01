"""r27.78의 이주·이개강·대이륜을 귀의 국소 좌표에서 조정한다."""

from functools import partial
import hashlib
import numpy as np
from scipy.spatial import cKDTree
from . import replay_brow, replay_concha as ear, work_review
from .replay_aperture import smooth

SOURCE = "replay-earAttachment-r27.78"
DIGEST = "14615c3d94ad0dccfc47d55c4ad750a29aa873c2c7f69221af1483da5c5a0b48"
TRAGUS = "tragusStrength"
BOWL = "conchaStrength"
RIDGE = "antihelixStrength"
FIELDS = (TRAGUS, BOWL, RIDGE)
REFLECT = np.array([-1, 1, 1])
NORMAL = np.array([0.6, 0, 0.8])


def strengths(request):
    values = tuple(request.get(field, 1.0) for field in FIELDS)
    if any(type(value) not in (int, float) or not 0 <= value <= 1 for value in values):
        raise ValueError("이주·이개강·대이륜 강도는 각각 0~1 범위입니다.")
    return values


def offset_mm(points_mm, rows, amounts):
    """귓바퀴의 뒤쪽 43개 링을 보존하고 중심 마감점까지 연속 변형한다."""
    x, y, z = points_mm.T
    u = 0.8 * (x - 80) - 0.6 * (z + 14)
    h = y - 814

    def field(center, height, width, radius, slope=0):
        return np.exp(
            -(((u - center - slope * (h - height)) / width) ** 2)
            - ((h - height) / radius) ** 2
        )

    tragus = 1.2 * field(-11, -6, 4, 6)
    bowl = -2.8 * (field(-4, -4, 7, 7) + field(-8, -12, 4, 4))
    ridge = (
        0.9 * field(2, 4, 8, 2.8, -1.25)
        + 0.8 * field(6, -1, 4.5, 9, 0.27)
        - 0.9 * field(-2, 10, 5, 5)
        + 0.8 * field(4, 11, 3, 6, 0.45)
    )
    return smooth((rows - 42) / 24) * (
        amounts[0] * tragus + amounts[1] * bowl + amounts[2] * ridge
    )


def shape(points, amounts):
    left = np.arange(ear.EAR_START, ear.EAR_END)
    rows = (left - ear.EAR_START) // ear.RING_SIZE
    left = left[rows > 42]
    distance, right = cKDTree(points).query(points[left] * REFLECT)
    if (
        distance.max() > 1e-7
        or np.unique(right).size != len(left)
        or np.any(points[right, 0] <= 0)
    ):
        raise ValueError("귀 내부와 중심 마감점의 좌우 대응을 확인하세요.")
    delta = (
        offset_mm(points[right] * 1000, rows[rows > 42], amounts)[:, None]
        * NORMAL
        * 0.001
    )
    result = points.copy()
    result[right] += delta
    result[left] += delta * REFLECT
    return result


def from_reviews(root, amounts=(1.0, 1.0, 1.0)):
    params = dict(zip(FIELDS, amounts, strict=True))
    strengths(params)
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.78 귀 부착각 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("귀 내부 조형 기준본을 확인하세요.")
    result = replay_brow.build(source, partial(shape, amounts=amounts))
    return result, dict(stages=[dict(reviewId=SOURCE, sha256=DIGEST)], **params)
