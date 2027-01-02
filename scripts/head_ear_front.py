"""r27.245의 정면 원화 마스크로 이륜 외곽을 보정하고 후연을 다듬는다."""

from hashlib import sha256

import numpy as np
from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates
from scipy.spatial import cKDTree

from scripts import head_material_review as material
from scripts.head_ear_balance import MIRROR, relax
from scripts.head_helix_roll import diffuse, fit, helix

SOURCE_HASH = "6ed7625cc229bf6323caa10326a0a0d45a9cce584520aef4cc404e381a297fbe"
FRONT = 0


def front_offsets(points, origin, axes, reference, visible):
    """원화와 모델의 부호 있는 거리 차이를 정면 경계 법선 방향의 mm 변위로 변환한다."""
    if reference.shape != visible.shape or not reference.any() or not visible.any():
        raise ValueError("정합된 정면 실루엣 두 장이 필요합니다.")

    def field(mask):
        mask = mask.astype(bool)
        return distance_transform_edt(mask) - distance_transform_edt(~mask)

    target = field(reference)
    source = field(visible)
    difference = gaussian_filter(target - source, 1.6)
    gy, gx = np.gradient(gaussian_filter(source, 1.6))
    uv = points * 1000 @ axes.T + origin

    def lookup(array):
        return map_coordinates(array, uv[:, 1::-1].T, order=1)

    x, y, _ = points.T * 1000
    smooth = fit.smooth
    weight = (
        lookup(difference)
        * smooth((9 - np.abs(lookup(source))) / 8)
        * smooth((abs(x) - 70) / 6)
        * smooth((y - 780) / 8)
        * smooth((848 - y) / 5)
    )
    return (
        -weight[:, None]
        * np.column_stack([lookup(gx), lookup(gy)])
        @ axes[:2, :2]
        / np.linalg.norm(axes[0]) ** 2
    )


def build(data, root, views, strength=0.7, *, setback_mm=0.65):
    if not 0 <= setback_mm <= 1.3:
        raise ValueError("후연 기본 후퇴량은 0~1.3 mm입니다.")
    if sha256(data).hexdigest() != SOURCE_HASH or not 0 < strength <= 1:
        raise ValueError("r27.245 원본과 0 초과 1 이하 강도를 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    trial = material.blink.ear.review.trial
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        reference = archive[trial.MASK][FRONT].astype(bool)
    visible = material.render(material.assemble(model), views, FRONT)[0][:, :, 0] > 0
    offset = front_offsets(
        points, *material.blink.ear.review.camera(FRONT, views), reference, visible
    )
    x, y, z = points.T * 1000
    smooth = fit.smooth
    target = points.copy()
    target[:, :2] += offset * 0.001 * strength
    weight = (
        smooth((abs(x) - 72) / 6)
        * smooth((94 - abs(x)) / 6)
        * smooth((-z - 32) / 6)
        * smooth((y - 793) / 14)
        * smooth((842 - y) / 10)
    )
    target = diffuse(target, faces, weight, 0.48)
    target[:, 2] -= weight * (
        setback_mm / 1000 + 0.00115 * np.exp(-(((y - 821) / 6) ** 2))
    )
    target[:, 2] += (
        0.002
        * smooth((abs(x) - 85) / 8)
        * smooth((y - 797) / 14)
        * smooth((843 - y) / 10)
        * smooth((-z - 18) / 10)
    )
    result = relax(points, target, faces)
    pair = cKDTree(points).query(points * MIRROR)[1]
    result = (result + result[pair] * MIRROR) / 2
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)
