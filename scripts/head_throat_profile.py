"""r27.216 턱밑 중앙과 목 하단의 단면을 다듬는다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np

from scripts.ear_primary_stage import MODEL
from scripts.head_reference_brows import display_glb, fit, geometry, surface
from scripts.head_reference_eyes import LID_END
from workflow.domains.modeling_studio import topology


def shape(p, strength):
    """권장 좌표계는 m이며 목 하단과 중앙 턱밑을 분리해 이동한다."""
    if not 0 <= strength <= 0.85:
        raise ValueError("강도는 0~0.85로 지정하세요.")
    x, y, z = (p * 1000).T
    s = fit.smooth
    w = (
        strength
        * s((27 - abs(x)) / 14)
        * s((z - 16) / 7)
        * s((32 - z) / 3)
        * s((y - 714) / 7)
        * s((737 - y) / 2)
    )
    q = p.copy()
    target = 27.75 + 0.15 * (y - 725) + 0.005 * (y - 725) ** 2 - 0.009 * x**2
    q[:, 2] += 0.001 * w * (target - z)
    radius = np.hypot(x, z + 14)
    lower = s((725 - y) / 10) * s((radius - 20) / 6)
    ratio = 1 + strength * lower * (
        (41 + 0.08 * (y - 718) - 6 * np.exp(-(y - 703) / 3)) / np.maximum(radius, 1) - 1
    )
    q[:, 0] *= ratio
    q[:, 2] += 0.001 * (z + 14) * (ratio - 1)
    q[LID_END:] = p[LID_END:]
    return q


SOURCE_SHA256 = "986faf64194a433d2e09939874c5a33978d3fcde84d50545a2de9b09f5a03012"
THROAT_PAIR = [16103, 61203]


def unfold(p, f):
    """r27.216의 역순 정점 두 개를 아래로 옮겨 목 전면을 편다."""
    local = f[np.isin(f, THROAT_PAIR).any(1)]
    previous = p
    for t in np.linspace(0, 1, 33)[1:]:
        q = p.copy()
        q[THROAT_PAIR, 1] -= 0.00035 * t
        fit.region_transfer.verify(previous, q, local, [])
        previous = q
    a, b, c = q[local].transpose(1, 0, 2)
    if np.any(np.cross(b - a, c - a)[:, 2] <= 0):
        raise ValueError("목 전면에 접힘이 남았습니다.")
    return q


def build(data, strength):
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise ValueError("r27.216 원본이 필요합니다.")
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    _, prim, p, f, _ = part
    if strength:
        p = unfold(p, f)
    q = shape(p, strength)
    fit.region_transfer.verify(p, q, f, [])
    surface.write_part(model, part, q, f)
    normals = surface.calculate_vertex_normals(q, f)
    for target in prim[display_glb.TARGETS]:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            surface.calculate_vertex_normals(q + delta, f) - normals,
            geometry.GLB_VECTOR_FORMAT,
        )
    blob = display_glb.compact_model(model)
    saved = geometry.parse_binary_model(blob, readonly=True)
    points, faces = surface.read_part(saved, 0)[2:4]
    if not np.array_equal(points[LID_END:], p[LID_END:]):
        raise ValueError("입술과 구강 영역 이동을 확인하세요.")
    if topology.self_intersections(points, faces)["count"]:
        raise ValueError("목 평활 후 자기 교차가 발생했습니다.")
    return blob


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--strength", type=float, default=0.65)
    args = parser.parse_args()
    data = build((args.source / MODEL).read_bytes(), args.strength)
    args.out.mkdir()
    (args.out / MODEL).write_bytes(data)
