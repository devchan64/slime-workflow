"""r27.236 전체 두상에서 양쪽 이륜의 중간 단면을 둥글게 만든다."""

import argparse
from hashlib import sha256
from pathlib import Path

import numpy as np

from scripts.head_ear_surface import fair, fit, helix

SOURCE_HASH = "3e05cb45191899ff0db4306eafaf53757511bddb7be86ca080fd3a4f4dc5e15e"


def round_section(points, height_mm):
    """귀 뿌리와 후면을 보호하고 바깥 끝으로 갈수록 전방 이동량을 줄인다."""
    if not 0 < height_mm <= 2:
        raise ValueError("이륜 단면 높이는 0 초과 2 mm 이하로 지정하세요.")
    x, y, z = points.T * 1000
    smooth = fit.smooth
    center = np.exp(-(((abs(x) - 89) / 4.5) ** 2) - ((y - 819) / 18) ** 4)
    band = (
        center
        * smooth((z + 41) / 6)
        * smooth((-z - 20) / 11)
        * smooth((abs(x) - 80) / 4)
    )
    result = points.copy()
    result[:, 2] += height_mm * 0.001 * band
    return result


def build(data, height_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.236 전체 두상 원본을 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    result = round_section(points, height_mm)
    weight = fit.smooth((abs(points[:, 0] * 1000) - 80) / 5)
    result += (fair(result, faces, 20) - result) * weight[:, None]
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--height-mm", type=float, default=1)
    args = parser.parse_args()
    blob = build((args.source / helix.MODEL).read_bytes(), args.height_mm)
    args.out.mkdir()
    (args.out / helix.MODEL).write_bytes(blob)
