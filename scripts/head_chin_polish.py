"""정면 적층 두상에서 입술 아래와 턱끝의 국소 이차 곡면을 대칭으로 복원한다."""

import argparse
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from scripts.ear_primary_stage import MODEL
from scripts.head_reference_brows import display_glb, fit, geometry, surface


def polish(p, f, radius):
    """같은 방향을 보는 이웃만 가중 회귀하고 법선 방향 이동량을 0.5mm로 제한한다."""
    if not 5 <= radius <= 18:
        raise ValueError("턱 평활 반경은 5~18mm로 지정하세요.")
    xyz = p * 1000
    n = surface.calculate_vertex_normals(xyz, f)
    x, y, z = xyz.T
    s = fit.smooth
    w = (
        s((y - 727) / 6)
        * s((765 - y) / 9)
        * s((z - 40) / 16)
        * s((45 - abs(x)) / 9)
        * s((n[:, 2] - 0.15) / 0.4)
    )
    tree = cKDTree(xyz)
    ref = [-1, 1, 1]
    dist, mirror = tree.query(xyz * ref)
    if (
        not np.any(w)
        or dist.max() > 1e-6
        or not np.array_equal(mirror[mirror], np.arange(len(p)))
    ):
        raise ValueError("좌우 대칭 두상과 턱 영역을 확인하세요.")
    move = np.zeros_like(xyz)
    for i in np.flatnonzero(w):
        ids = tree.query_ball_point(xyz[i], radius)
        a = xyz[ids] - xyz[i]
        u = np.cross(n[i], [0, 1, 0])
        u /= np.linalg.norm(u)
        v = np.cross(n[i], u)
        b, c = a @ u, a @ v
        basis = np.column_stack((np.ones(len(a)), b, c, b * b, b * c, c * c))
        weight = (1 - np.linalg.norm(a, axis=1) / radius) ** 2 * s(
            (n[ids] @ n[i] - 0.4) / 0.4
        )
        coeff, _, rank, _ = np.linalg.lstsq(
            basis * weight[:, None], (a @ n[i]) * weight, rcond=None
        )
        if rank == 6:
            move[i] = n[i] * np.clip(coeff[0], -0.5, 0.5) * w[i]
    q = p + 0.0005 * (move + move[mirror] * ref)
    fit.region_transfer.verify(p, q, f, [])
    return q


def build(data, radius):
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    _, prim, p, f, _ = part
    q = polish(p, f, radius)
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
    parser.add_argument("--radius", type=float, default=16)
    args = parser.parse_args()
    data = build((args.source / MODEL).read_bytes(), args.radius)
    args.out.mkdir()
    (args.out / MODEL).write_bytes(data)
