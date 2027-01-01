"""원화 단독 두상의 양쪽 귀를 같은 국소 좌표로 조형한다."""

import hashlib
import numpy as np
from . import (
    fresh_face,
    geometry,
    lip_profile,
    replay_brow,
    replay_ear_relief,
    surface,
    work_review,
)
from .replay_aperture import smooth

STAGE = "freshEarRelief"
SOURCE = "replay-freshFace-r27.90"
DEFAULT = (0.45, 0.85, 0.65)


def strengths(request):
    fields = replay_ear_relief.FIELDS
    values = dict(zip(fields, DEFAULT, strict=True))
    values.update(request)
    return replay_ear_relief.strengths(values)


def shape(points, amounts):
    """X축 돌출만 조절한다. 귀 뒤와 측두부로 이어지는 경계에서 변위를 감쇠한다."""
    tragus, bowl, ridge = strengths(
        dict(zip(replay_ear_relief.FIELDS, amounts, strict=True))
    )
    x, y, z = (points * 1000).T
    lateral = abs(x)
    ids = np.flatnonzero(
        (lateral > 66) & (lateral < 89) & (y > 793) & (y < 845) & (z > -34) & (z < 1)
    )
    u, h = -z[ids] - 14, y[ids] - 814

    def bump(center, height, width, radius, slope=0):
        return np.exp(
            -(((u - center - slope * (h - height)) / width) ** 2)
            - ((h - height) / radius) ** 2
        )

    fade = (
        smooth((lateral[ids] - 66) / 5)
        * smooth((89 - lateral[ids]) / 6)
        * smooth((15 + u) / 5)
        * smooth((20 - u) / 5)
        * smooth((21 + h) / 6)
        * smooth((31 - h) / 7)
    )
    rim = 3.6 * bump(-0.7, -1, 3.5, 5, -0.22)
    floor = 3.8 * bump(5.5, -3, 4.5, 6, -0.2)
    fold = (
        3.1 * bump(6, 6, 6, 3.2, -0.85)
        + 1.8 * bump(12, 2, 3, 9)
        - 2 * bump(5, 14, 5, 6)
    )
    result = points.copy()
    result[ids, 0] += (
        np.sign(x[ids]) * fade * (tragus * rim - bowl * floor + ridge * fold) * 0.001
    )
    return result


def from_reviews(root, amounts=DEFAULT):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("원화 단독 안면 마감 r27.90이 필요합니다.")
    blob = work_review.read_asset(root, item, work_review.MODEL)
    return apply_generated(blob, amounts)


def apply_generated(blob, amounts):
    """등록본과 원화 재생성본에 동일한 입력 해시 검사와 조형을 적용한다."""
    if hashlib.sha256(blob).hexdigest() != fresh_face.RESULT_HASH:
        raise ValueError("r27.90의 원본 해시를 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, amounts)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(
        stages=[dict(reviewId=SOURCE, sha256=fresh_face.RESULT_HASH)], deformation=stats
    )
    report.update(zip(replay_ear_relief.FIELDS, amounts, strict=True))
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
