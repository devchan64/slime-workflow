"""r27.217 정면 눈꺼풀의 중앙과 외안각 높이를 구면 회전으로 조절한다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np

from scripts.ear_primary_stage import MODEL
from scripts.head_reference_eyes import (
    EYE_HEIGHT_MM,
    clearance,
    display_glb,
    fit,
    geometry,
    surface,
)
from workflow.domains.modeling_studio import face_motion_review, replay_lashes

SOURCE_HASH = "8425a0b983ceeb3594592aa1ff4bdd97cc6ca764ed24d2b116f73b70fe683f22"
SKIN_AND_LASHES = (0, 8, 9)
PIVOT_DEPTH_MM = 51


def arch(points, strength):
    """안구 축을 기준으로 회전해 안구까지의 거리를 유지한다."""
    x, y, z = points.T * 1000
    h = abs(x)
    dy = y - EYE_HEIGHT_MM
    dz = z - PIVOT_DEPTH_MM
    s = fit.smooth
    mask = (
        s((h - 12) / 11)
        * s((61 - h) / 10)
        * s((dy + 2) / 7)
        * s((25 - dy) / 13)
        * s((dz + 1) / 9)
        * s((36 - dz) / 10)
    )
    theta = (
        strength
        * mask
        * (0.065 * np.exp(-(((h - 32) / 9) ** 2)) - 0.084 * s((h - 39) / 10))
    )
    q = points.copy()
    q[:, 1] += 0.001 * (dy * (np.cos(theta) - 1) + dz * np.sin(theta))
    q[:, 2] += 0.001 * (dz * (np.cos(theta) - 1) - dy * np.sin(theta))
    return q


def shape_part(points, strength, index):
    """속눈썹은 12개 정점 단면을 뿌리의 이동량만큼 평행 이동한다."""
    if index == 0:
        return arch(points, strength)
    roots = (points[::12] + points[11::12]) / 2 - [
        0,
        0,
        replay_lashes.ROOT_GAP_MM / 1000,
    ]
    return points + np.repeat(arch(roots, strength) - roots, 12, axis=0)


def build(data, strength):
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH or not 0 <= strength <= 1.5:
        raise ValueError("r27.217과 0~1.5 범위의 강도가 필요합니다.")
    model = geometry.parse_binary_model(data)
    for i in SKIN_AND_LASHES:
        part = surface.read_part(model, i)
        _, prim, p, f, _ = part
        q = shape_part(p, strength, i)
        fit.region_transfer.verify(p, q, f, [])
        surface.write_part(model, part, q, f)
        normals = surface.calculate_vertex_normals(q, f)
        for target in prim[display_glb.TARGETS]:
            delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
            posed = shape_part(p + delta, strength, i)
            fit.region_transfer.verify(p + delta, posed, f, [])
            target[geometry.VERTEX_POSITION_FIELD] = model.append_accessor_values(
                posed - q, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
            )
            target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
                surface.calculate_vertex_normals(posed, f) - normals,
                geometry.GLB_VECTOR_FORMAT,
            )
    clearance(model)
    face_motion_review.lash_indices(
        [surface.read_part(model, j)[2:4] for j in range(10)]
    )
    return display_glb.compact_model(model)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--strength", type=float, default=0.6)
    args = parser.parse_args()
    blob = build((args.source / MODEL).read_bytes(), args.strength)
    args.out.mkdir()
    (args.out / MODEL).write_bytes(blob)
