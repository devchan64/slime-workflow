"""정면 적층 두상에서 절개 경계와 구강을 고정해 아랫입술 가로선을 다듬는다."""

import argparse
from pathlib import Path

import numpy as np

from scripts.ear_primary_stage import MODEL
from scripts.head_reference_muzzle import (
    CENTER,
    RINGS,
    display_glb,
    eyes,
    fit,
    geometry,
    replay_mouth,
    surface,
)


def curve(p, grid, width):
    """열 간격이 다른 입술 루프를 실제 가로 거리로 가중한다."""
    if not 1 <= width <= 5:
        raise ValueError("가중 폭은 1~5mm 범위로 지정하세요.")
    q = p.copy()
    for i, row in enumerate(grid[: RINGS - 1]):
        x, _, _ = (p[row] * 1000).T
        ids = row[(abs(x) < 15) & (p[grid[0], 1] * 1000 < CENTER)]
        xx = p[ids, 0] * 1000
        weight = np.exp(-0.5 * ((xx[:, None] - xx) / width) ** 2)
        weight /= weight.sum(1)[:, None]
        w = (
            fit.smooth((11 - abs(xx)) / 5)
            * fit.smooth((11 - i) / 4)
            * fit.smooth((i + 1) / 3)
        )
        q[ids, 1:] += w[:, None] * (weight @ p[ids, 1:] - p[ids, 1:]) * [1, 0.36]
    return q


def polish(p, f, width):
    grid = np.arange(eyes.LID_END, len(p) - 1).reshape(
        RINGS + len(replay_mouth.SECTIONS), -1
    )
    if grid.shape[1] != 114:
        raise ValueError("입술 루프 구성을 확인하세요.")
    q = curve(p, grid, width)
    fit.region_transfer.verify(p, q, f, [])
    return q


def build(data, width):
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    _, prim, p, f, _ = part
    q = polish(p, f, width)
    surface.write_part(model, part, q, f)
    normals = surface.calculate_vertex_normals(q, f)
    for target in prim[display_glb.TARGETS]:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            surface.calculate_vertex_normals(q + delta, f) - normals,
            geometry.GLB_VECTOR_FORMAT,
        )
    return display_glb.compact_model(model)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--width", type=float, default=3.5)
    args = parser.parse_args()
    data = build((args.source / MODEL).read_bytes(), args.width)
    args.out.mkdir()
    (args.out / MODEL).write_bytes(data)
