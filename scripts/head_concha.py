"""전체 두상에서 이개강 주위를 감싸는 대이륜의 곡선을 대칭 조형한다."""

from hashlib import sha256

import numpy as np
from scipy.spatial import cKDTree

from scripts.head_helix_roll import fit, helix

SOURCE_HASH = "c3bdf0ac467acdbfd7c4708a728852560be26bfc8d0265066f80f6c9bc196a20"


def relief(points, height_mm):
    """측면 YZ 구조선으로부터 거리를 계산해 X 방향으로만 볼륨을 더한다."""
    if not 0 < height_mm <= 5:
        raise ValueError("대이륜 높이는 0 초과 5 mm 이하입니다.")
    x, y, z = points.T * 1000
    smooth = fit.smooth
    span = (
        smooth((abs(x) - 65) / 5)
        * smooth((88 - abs(x)) / 6)
        * smooth((y - 796) / 6)
        * smooth((828 - y) / 5)
        * smooth((z + 33) / 5)
        * smooth((-z - 8) / 7)
    )
    t = np.linspace(-1.25, 1.24, 180)
    path = np.column_stack([811 + 13 * np.sin(t), -14 - 14 * np.cos(t)])
    distance = np.full_like(y, np.inf)
    active = span > 0
    distance[active] = cKDTree(path).query(np.column_stack([y[active], z[active]]))[0]
    ridge = np.exp(-((distance / 4.2) ** 2))
    basin = np.exp(-(((z + 21) / 5) ** 2) - ((y - 811) / 5) ** 2)
    result = points.copy()
    result[:, 0] += np.sign(x) * height_mm * 0.001 * span * (ridge - 0.38 * basin)
    return result


def build(data, height_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("대이륜 조형은 r27.248 전체 두상에서 시작합니다.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    result = relief(points, height_mm)
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)
