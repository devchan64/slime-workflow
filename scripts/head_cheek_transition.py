"""r27.223 눈 밑 바깥쪽에 좌우 대칭으로 볼륨을 더한다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np

from scripts.head_lid_seal import (
    BACK,
    LID_END,
    LID_START,
    MODEL,
    ROWS,
    WIDTH,
    clearance,
    display_glb,
    fit,
    geometry,
    surface,
    topology,
    update,
)

SOURCE_HASH = "fcb8cf9b64219c76484aa760271395a3549d98e79a0428e7b13aabc06c744bb6"


def shape(p, depth_mm):
    """안구와 접촉선에 접근할수록 이동량을 줄인다. 좌표는 m로 받는다."""
    if not 0 <= depth_mm <= 2:
        raise ValueError("0~2mm 범위로 지정하세요.")
    x, y, z = p.T * 1000
    s = fit.smooth
    w = (
        s((z - 36) / 20)
        * s((831 - y) / 10)
        * s((y - 780) / 13)
        * s((abs(x) - 16) / 15)
        * s((74 - abs(x)) / 15)
    )
    radius = np.sqrt((abs(x) - 34.5) ** 2 + (y - 829.8) ** 2 + (z - 49.4) ** 2)
    w *= s((radius - 19.5) / 4)
    q = p.copy()
    q[:, 2] += (
        depth_mm
        * 0.001
        * w
        * np.exp(-(((abs(x) - 53) / 16) ** 2) - ((y - 820) / 11) ** 2)
    )
    layers = q[LID_START:LID_END].reshape(2, ROWS, WIDTH, 3)
    original = p[LID_START:LID_END].reshape(layers.shape)
    fade = np.r_[np.linspace(1, 0, BACK), np.linspace(0, 1, ROWS - BACK)]
    layers[:] = original + (layers - original) * fade[None, :, None, None]
    return q


def build(data, depth_mm):
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.223 원본이 필요합니다.")
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    _, prim, p, f, _ = part
    q = shape(p, depth_mm)
    fit.region_transfer.verify(p, q, f, [])
    surface.write_part(model, part, q, f)
    for target in prim[display_glb.TARGETS]:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        fit.region_transfer.verify(p + delta, q + delta, f, [])
        update(model, target, q, f, q + delta)
    blob = display_glb.compact_model(model)
    saved = geometry.parse_binary_model(blob, readonly=True)
    clearance(saved)
    if topology.self_intersections(*surface.read_part(saved, 0)[2:4])["count"]:
        raise ValueError("눈 밑 조형 후 자기 교차가 발생했습니다.")
    return blob


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--depth", type=float, default=1.6)
    args = parser.parse_args()
    blob = build((args.source / MODEL).read_bytes(), args.depth)
    args.out.mkdir()
    (args.out / MODEL).write_bytes(blob)
