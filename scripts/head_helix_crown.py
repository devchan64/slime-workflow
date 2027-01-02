"""r27.238 이륜 상단의 앞뒤 위치와 높이를 함께 조정한다."""

from hashlib import sha256

import numpy as np

from scripts.head_helix_roll import diffuse, fit, helix

SOURCE_HASH = "0f9aae762b31ff09fe5fde9f0484bb68244108238a3a9263c774169bbd216cb9"


def crown(points, faces, retreat_mm):
    """귀 뿌리와 하단을 고정하고 상단의 돌출을 줄이면서 뒤쪽 능선을 올린다."""
    if not 0 < retreat_mm <= 4:
        raise ValueError("이륜 상단 후퇴량은 0 초과 4 mm 이하로 지정하세요.")
    x, y, z = points.T * 1000
    smooth = fit.smooth
    span = (
        smooth((abs(x) - 76) / 8)
        * smooth((y - 820) / 11)
        * smooth((849 - y) / 8)
        * smooth((-z - 6) / 8)
        * smooth((z + 41) / 8)
    )
    upper = np.exp(-(((y - 840) / 7) ** 2) - ((z + 19) / 9) ** 2)
    inner = np.exp(-(((y - 832) / 6) ** 2) - ((z + 31) / 6) ** 2)
    rear = np.exp(-(((z + 32) / 5) ** 2) - ((y - 836) / 6) ** 2)
    result = points.copy()
    result[:, 2] += retreat_mm * 0.001 * span * (0.12 * inner - upper)
    result[:, 1] += span * 0.001 * (1.6 * rear - 0.8 * upper)
    result = diffuse(result, faces, span, 0.24)
    fit.region_transfer.verify(points, result, faces, [])
    return result


def build(data, retreat_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.238 전체 두상 원본을 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    result = crown(*part[2:4], retreat_mm)
    return helix.encode(model, part, result, 0)
