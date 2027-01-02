"""r27.232의 구강과 입술 접촉선을 고정하고 바깥 입술의 볼륨과 색을 분리해 조절한다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np

from scripts.head_lower_lip import (
    CENTER,
    MODEL,
    RINGS,
    display_glb,
    eyes,
    fit,
    geometry,
    replay_mouth,
    surface,
)
from scripts.head_reference_muzzle import appearance

SOURCE_HASH = "96674c72e890c26f6c4653cb724190bc1638a8bbe59cbe6e6aade68912df04f9"


def contour(points, colors, grid, fullness):
    """양쪽 입꼬리에 가까워질수록 깊이 변위를 줄인다. 첫 루프와 절개선은 그대로 둔다."""
    if not 0 <= fullness <= 2:
        raise ValueError("아랫입술 돌출은 0~2mm 범위입니다.")
    q = points.copy()
    tint = colors.copy()
    upper = points[grid[0], 1] * 1000 > CENTER
    for i, row in enumerate(grid[1 : RINGS - 1], 1):
        h = np.abs(points[row, 0]) * 1000
        w = fit.smooth((20 - h) / 10)
        bow = np.exp(-(((h - 6) / 4.5) ** 2))
        t = i / (RINGS - 1)
        q[row, 2] += (
            0.001
            * w
            * np.sin(t * np.pi) ** 2
            * np.where(upper, 0.27 * bow - 0.14, fullness)
        )
        q[row, 1] += (
            0.001
            * w
            * np.sin(t * np.pi) ** 2
            * np.where(upper, 0.55 * bow - 0.25, -0.18)
        )
        edge = fit.smooth((t - 0.69) / 0.32)
        boundary = 0.21 + 0.18 * (1 - bow) + 0.25 * (1 - w)
        blend = np.where(
            upper,
            fit.smooth((t - boundary + 0.15) / 0.24),
            fit.smooth((t - 0.12) / 0.45),
        )
        lip = np.where(upper[:, None], [236, 149, 94], [255, 182, 137])
        target = lip * (1 - edge) + np.array([132, 60, 32]) * edge
        weight = blend[:, None] * 0.92
        tint[row] = (
            colors[row] ** (1 / 2.2) * (1 - weight) + target / 255 * weight
        ) ** 2.2
    return q, tint


def soften(colors, grid, points):
    """절개선의 어두운 색은 유지하고 윗입술의 경계와 아랫입술 중앙 하이라이트를 분리한다."""
    tint = colors.copy()
    upper = points[grid[0], 1] * 1000 > CENTER
    for i, row in enumerate(grid[1 : RINGS - 1], 1):
        h = np.abs(points[row, 0]) * 1000
        w = fit.smooth((21 - h) / 9)
        bow = np.exp(-(((h - 6) / 4.5) ** 2))
        t = i / (RINGS - 1)
        border = 0.25 + 0.16 * (1 - bow) + 0.19 * (1 - w)
        shift = fit.smooth((t - border + 0.09) / 0.18)
        fade = fit.smooth((0.95 - t) / 0.18)
        desired = np.where(
            upper[:, None],
            np.array([255, 187, 135]) - shift[:, None] * [0, 18, 29],
            np.array([255, 194, 146]),
        )
        mix = (w * fade * fit.smooth(t / 0.43))[:, None]
        tint[row] = (colors[row] ** (1 / 2.2) * (1 - mix) + desired / 255 * mix) ** 2.2
    return tint


def build(data, fullness, *, color_only=False):
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.232 두상 원본이 필요합니다.")
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    _, prim, p, f, _ = part
    grid = np.arange(eyes.LID_END, len(p) - 1).reshape(
        RINGS + len(replay_mouth.SECTIONS), 114
    )
    attrs = prim[display_glb.ATTRIBUTES]
    field = appearance.VERTEX_COLOR_FIELD
    colors = model.read_accessor_values(attrs[field])
    if color_only:
        attrs[field] = model.append_accessor_values(
            soften(colors, grid, p), geometry.GLB_VECTOR_FORMAT
        )
        return display_glb.compact_model(model)
    q, tint = contour(p, colors, grid, fullness)
    fit.region_transfer.verify(p, q, f, [])
    surface.write_part(model, part, q, f)
    attrs[field] = model.append_accessor_values(tint, geometry.GLB_VECTOR_FORMAT)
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
    parser.add_argument("--fullness", type=float, default=0.55)
    parser.add_argument("--color-only", action="store_true")
    args = parser.parse_args()
    blob = build(
        (args.source / MODEL).read_bytes(), args.fullness, color_only=args.color_only
    )
    args.out.mkdir()
    (args.out / MODEL).write_bytes(blob)
