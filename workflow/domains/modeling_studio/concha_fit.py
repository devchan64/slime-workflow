"""r27.132의 이주·이개강에 네 시점 깊이와 면 굴곡을 함께 최적화한 변위를 적용한다."""

import hashlib
import numpy as np
from scipy.spatial.distance import cdist
from . import (
    geometry,
    lip_profile,
    replay_brow,
    replay_lashes,
    replay_lid_fit,
    surface,
    trial_review,
    work_review,
)
from .replay_aperture import smooth

SOURCE = "replay-helixLift-r27.132"
DIGEST = "25febad9a7a143f0e79d2641124b229963a6f5ba084dc245005b7b7465c3f91a"
STAGE = "conchaFit"
STRENGTH = "conchaFitStrength"
ANCHORS = tuple(
    (width, height, back)
    for width in (68, 74, 80)
    for height in (804, 810, 816, 822, 828)
    for back in (9, 15, 21, 27)
)
# 각 제어점의 바깥쪽·위쪽·앞쪽 변위(mm). 좌우에 동일한 국소 좌표를 사용한다.
OFFSETS = (
    (1.36016, -0.09971, 0.43572),
    (1.66737, 0.17798, -0.52232),
    (-1.0292, -0.50125, -2.0),
    (-2.0, 0.45814, -2.0),
    (0.6439, 0.44771, 0.56665),
    (1.48888, -0.15848, 0.54628),
    (1.73094, -0.38268, -0.13615),
    (0.52664, -0.06325, -1.12181),
    (1.18668, -0.3001, -0.22163),
    (0.98769, -0.9119, 0.41232),
    (1.9607, -0.61307, 0.18235),
    (0.47, 0.02902, 0.19947),
    (1.24156, -0.47803, 0.42336),
    (0.3776, -0.57474, 0.0812),
    (0.18894, -0.11556, 0.03058),
    (0.01427, -0.00339, 0.00188),
    (0.5381, -0.05761, 0.11301),
    (0.00504, -0.00835, -0.00206),
    (0.0076, -0.00256, 0.00355),
    (0.00031, -8e-05, 0.00017),
    (-0.27654, 0.21437, 0.25813),
    (-0.21753, 0.4024, 0.247),
    (-0.93981, 0.02534, -1.68302),
    (-2.0, -2.0, -2.0),
    (0.67977, 1.14223, 0.75798),
    (-0.65722, 1.26897, 1.38923),
    (2.0, 0.09325, 1.46427),
    (0.92867, -0.6384, -0.97703),
    (-0.7457, 0.00725, -1.18504),
    (-1.11152, -1.21318, 0.69318),
    (2.0, -0.05792, -0.95297),
    (0.55145, -0.00799, -0.07531),
    (0.78632, -0.89284, -0.13615),
    (2.0, -1.15494, 0.6575),
    (2.0, -0.58428, 2.0),
    (0.39082, -0.05734, 0.08176),
    (-0.49062, 0.37155, -0.58234),
    (0.36158, -0.07578, -0.12672),
    (0.57318, -0.1518, 0.3124),
    (0.05314, -0.00016, -0.00078),
    (-0.02986, 0.00348, -0.01915),
    (-0.95392, 0.0596, -0.64006),
    (-2.0, 1.95917, 2.0),
    (2.0, 1.65598, 2.0),
    (-0.03555, 0.09456, 0.02902),
    (-0.07517, 0.13037, 0.13862),
    (-1.33513, -0.43313, -0.23498),
    (0.65196, 1.35366, 2.0),
    (-0.44965, 0.18519, -0.28382),
    (-0.0927, 1.06401, -0.71911),
    (-1.62476, 0.29827, 0.12486),
    (0.32573, 0.8061, -0.73381),
    (-0.27435, 0.10069, -0.52762),
    (-0.82345, 0.41113, -0.40703),
    (0.95119, -0.69586, 0.56114),
    (2.0, 0.45888, -1.18633),
    (-0.18268, 0.06384, -0.53021),
    (1.20954, 0.51685, -2.0),
    (1.99464, 1.04816, -1.70558),
    (0.66934, 0.47928, -0.84049),
)


def basis(points):
    """외피에서만 제어점 가중치를 만든다. 가장자리는 변위가 0으로 수렴한다."""
    x, y, z = points[: replay_lashes.SOCKET_START].T * 1000
    width, back = abs(x), -z
    weight = (
        smooth((width - 60) / 7)
        * smooth((86 - width) / 6)
        * smooth((y - 796) / 10)
        * smooth((835 - y) / 9)
        * smooth((back + 1) / 9)
        * smooth((32 - back) / 7)
    )
    ids = np.flatnonzero(weight > 0)
    coords = np.column_stack((width[ids], y[ids], back[ids]))
    matrix = np.exp(-((cdist(coords, ANCHORS) / 4.5) ** 2))
    matrix *= weight[ids, None] / (0.05 + matrix.sum(axis=1, keepdims=True))
    return ids, matrix


def shape(points, strength):
    if type(strength) not in (int, float) or not 0 <= strength <= 1:
        raise ValueError("이개강 조형 강도는 0~1 범위입니다.")
    result = points.copy()
    if not strength:
        return result
    ids, matrix = basis(points)
    delta = matrix @ OFFSETS
    delta[:, 0] *= np.sign(points[ids, 0])
    result[ids] += delta * (strength * 0.001)
    return result


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.132 검수본이 필요합니다.")
    camera = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength, camera
    )


def apply_generated(blob, strength, camera):
    if (
        hashlib.sha256(blob).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("이개강 기준본과 카메라를 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, strength)
    # GLB에 저장되는 좌표로 기본 법선과 표정 법선을 함께 계산한다.
    adjusted = adjusted.astype(np.float32).astype(points.dtype)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = {
        "stages": [{"reviewId": SOURCE, "sha256": DIGEST}],
        "deformation": stats,
        STRENGTH: strength,
    }
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
