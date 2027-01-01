"""r27.107의 이주와 이개강 경계를 곡선으로 조형하고 이륜 외곽을 정합한다."""

import hashlib
import numpy as np
from scipy.interpolate import PchipInterpolator
from . import geometry, lip_profile, replay_brow, surface, work_review
from .replay_aperture import smooth

STAGE = "earLandmarks"
SOURCE = "replay-auricleTurn-r27.107"
DIGEST = "7addbb7186b333547387a5942181350650d7abf11791b6c1d670eae16314a84a"
STRENGTH = "earLandmarkStrength"
TRAGUS = ((799, 803, 812, 818, 825, 831), (12, 12, 15, 13, 15, 18))
CONCHA = ((799, 806, 812, 818, 824, 831), (15, 22, 26, 23, 16, 18))


def relief(u, y, z):
    """측면과 사선에서 짚은 두 경계 사이에 홈을 만든다. 단위는 mm다."""
    fade = (
        smooth((u - 62) / 8)
        * smooth((89 - u) / 6)
        * smooth((y - 793) / 7)
        * smooth((841 - y) / 8)
        * smooth((z + 33) / 6)
        * smooth((2 - z) / 7)
        * smooth((y - 797) / 6)
        * smooth((829 - y) / 6)
    )
    edge = PchipInterpolator(*TRAGUS)(y.clip(799, 831))
    rim = PchipInterpolator(*CONCHA)(y.clip(799, 831))

    def band(center, width):
        return np.exp(-(((z + center) / width) ** 2)) * fade

    peak = band(edge - 2.8, 3.6) * np.exp(-(((y - 813) / 5.4) ** 2))
    groove = band(edge + 1.7, 3.4) * smooth((y - 799) / 5) * smooth((827 - y) / 8)
    ridge = band(rim, 3.7) * np.exp(-(((y - 815) / 9) ** 2))
    floor = band((edge + rim) / 2, 5) * np.exp(-(((y - 810) / 8) ** 2))
    return 3 * peak - 2 * groove + 2 * ridge - floor


def shape(points, strength):
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("귀 구조선 강도는 0~1 범위입니다.")
    result = points.copy()
    x, y, z = points.T * 1000
    u = abs(x)
    rim = (
        smooth((u - 68) / 17)
        * smooth((y - 788) / 15)
        * smooth((853 - y) / 10)
        * smooth((-z - 7) / 16)
        * smooth((z + 56) / 11)
        * smooth((y - 797) / 24)
    )
    result[:, 0] += strength * 0.001 * np.sign(x) * relief(u, y, z)
    result[:, 2] += strength * 0.005 * rim
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.107 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("귀 구조선 조형 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        deformation=stats,
    )
    report[STRENGTH] = strength
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
