"""r27.239 전체 두상에서 귓불 위 이륜의 폭과 두께를 보완한다."""

from hashlib import sha256

import numpy as np

from scripts.head_helix_roll import diffuse, fit, helix

SOURCE_HASH = "a6806aa88d74a6b3f9d00cb6ed9147684be8ca295451522db331007020daf716"


def bridge(points, lateral_mm):
    """정면 폭과 측면 외곽을 독립적으로 다룬다. 측면에서 가장 뒤에 있는 정점은 앞으로 당기지 않는다."""
    if not 0 <= lateral_mm <= 4:
        raise ValueError("귓불 연결부의 외측 보정량은 0~4 mm로 지정하세요.")
    x, y, z = points.T * 1000
    smooth = fit.smooth
    span = (
        smooth((abs(x) - 74) / 6)
        * smooth((y - 782) / 6)
        * smooth((816 - y) / 9)
        * smooth((-z - 10) / 9)
        * smooth((z + 42) / 6)
    )
    result = points.copy()
    result[:, 0] += (
        np.sign(x)
        * lateral_mm
        * 0.001
        * span
        * np.exp(-(((y - 798) / 9) ** 2) - ((z + 26) / 7) ** 2)
        * smooth((abs(x) - 77) / 7)
    )
    result[:, 2] += (
        span
        * 0.001
        * np.exp(-(((y - 798) / 8) ** 2))
        * (2.8 * smooth((z + 35) / 6) * smooth((-z - 16) / 9))
    )
    return result, span


def build(data, lateral_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.239 전체 두상 원본을 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    moved, span = bridge(points, lateral_mm)
    result = diffuse(moved, faces, span, 0.38)
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)
