"""r27.240 두상의 대이륜 능선과 이개강, 이주를 함께 조형한다."""

from hashlib import sha256

import numpy as np

from scripts.head_helix_roll import diffuse, fit, helix

SOURCE_HASH = "60c3abf9d5cd03676617079362baf54972acdbd6db6c42e51fd2af833e335dee"


def relief(points, height_mm):
    """이륜 외곽과 귓불을 보호한다. 높이는 대이륜 기준이며 이주는 별도 배율로 조형한다."""
    if not 0 < height_mm <= 4:
        raise ValueError("대이륜 높이는 0 초과 4 mm 이하로 지정하세요.")
    x, y, z = points.T * 1000
    smooth = fit.smooth
    span = (
        smooth((abs(x) - 67) / 5)
        * smooth((89 - abs(x)) / 6)
        * smooth((y - 795) / 8)
        * smooth((834 - y) / 7)
        * smooth((-z - 4) / 6)
        * smooth((z + 34) / 6)
    )
    ridge = np.exp(
        -(((y - 821 - 0.45 * (z + 21) + 0.028 * (z + 21) ** 2) / 4.1) ** 2)
        - ((z + 21) / 9) ** 4
    )
    bowl = np.exp(-(((y - 810) / 7) ** 2) - ((z + 20) / 6) ** 2)
    tragus = np.exp(-(((y - 810) / 5) ** 2) - ((z + 14) / 5) ** 2)
    result = points.copy()
    result[:, 0] += (
        np.sign(x) * height_mm * 0.001 * span * (ridge - 0.65 * bowl + 1.45 * tragus)
    )
    return result, span


def build(data, height_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.240 전체 두상 원본을 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    moved, span = relief(points, height_mm)
    result = diffuse(moved, faces, span, 0.45)
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)
