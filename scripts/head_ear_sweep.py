"""r27.242 이륜의 앞뒤 두께와 이개강 아래 경계를 조정한다."""

from hashlib import sha256

import numpy as np

from scripts.head_ear_fork import section
from scripts.head_helix_roll import diffuse, fit, helix

SOURCE_HASH = "28eb67b66336d316724d50ac0245bd986601b98749b8633f95220cd95c4fa66f"


def sculpt(points, faces, advance_mm):
    if not 0 <= advance_mm <= 4:
        raise ValueError("이륜 앞면 보정량은 0~4 mm로 지정하세요.")
    x, y, z = points.T * 1000
    smooth = fit.smooth
    span = (
        smooth((abs(x) - 78) / 11)
        * smooth((y - 788) / 13)
        * smooth((847 - y) / 12)
        * smooth((-z - 15) / 9)
    )
    rim = span * smooth((z + 41) / 10)
    arc = 799 - 0.33 * (z + 19) + 0.028 * (z + 19) ** 2
    lip = (
        smooth((abs(x) - 66) / 5)
        * smooth((85 - abs(x)) / 6)
        * smooth((z + 30) / 6)
        * smooth((-z - 7) / 6)
        * np.exp(-(((y - arc) / 2.7) ** 2))
    )
    moved = points.copy()
    moved[:, 2] += advance_mm * 0.001 * rim
    moved[:, 0] += np.sign(x) * 0.0014 * lip
    # 중앙만 전진시키면 위아래가 패여 보이므로 후연도 두 구간에서 둥글게 편다.
    moved[:, 2] -= (
        0.001
        * smooth((abs(x) - 77) / 7)
        * smooth((-z - 22) / 9)
        * (
            2.5 * np.exp(-(((y - 800) / 6) ** 2))
            + 2.0 * np.exp(-(((y - 834) / 6) ** 2))
        )
    )
    result = diffuse(moved, faces, np.maximum(span, lip), 0.49)
    result[:, 0] = moved[:, 0] + (result[:, 0] - moved[:, 0]) * smooth(
        (94 - abs(x)) / 3
    )
    fit.region_transfer.verify(points, result, faces, [])
    return result


def build(data, advance_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.242 전체 두상 원본을 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    result = sculpt(*part[2:4], advance_mm)
    return helix.encode(model, part, result, 0)


def thickness(points, faces):
    """두개골이 겹치지 않는 외측 이륜에서 전후 최외곽 간 거리를 측정한다."""
    coords = points[:, [2, 1, 0]]
    reverse = coords * [-1, 1, 1]
    offset = np.array([90.0])
    return [
        {
            "xMm": 90,
            "yMm": y,
            "spanMm": float(
                section(coords, faces, y, offset)[0]
                + section(reverse, faces, y, offset)[0]
            ),
        }
        for y in (810, 820, 830)
    ]


def compare(before, after):
    def measure(data):
        _, part, _ = helix.prepare(data, 0)
        return thickness(*part[2:4])

    return {"before": measure(before), "after": measure(after)}
