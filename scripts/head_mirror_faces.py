"""정면 적층 두상에서 좌우 삼각 분할을 통일하고 중심선에 걸친 마름모를 재분할한다."""

import argparse
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from scripts.ear_primary_stage import MODEL
from workflow.domains.modeling_studio import (
    contacts,
    display_glb,
    geometry,
    section_review,
    surface,
)


def mirror(points, faces):
    """정점 순서는 보존한다. 중심선 부근에서 겹치는 좌우 쌍은 각각 0.01mm로 벌린다."""
    p = points.copy()
    d, pair = cKDTree(p).query(p * surface.REFLECTION)
    if d.max() > 1e-9 or not np.array_equal(pair[pair], np.arange(len(p))):
        raise ValueError("정확한 좌우 대응이 필요합니다.")
    center = pair == np.arange(len(p))
    x = p[:, 0]
    x[center] = 0
    tiny = (~center) & (abs(x) < surface.PAIR_TOLERANCE)
    x[tiny] = np.sign(x[tiny]) * 1e-5
    cross = (x[faces].min(1) < 0) & (x[faces].max(1) > 0)
    half = faces[(x[faces].max(1) <= 0) & (x[faces].min(1) < 0)].tolist()
    diamonds = {}
    for tri in faces[cross]:
        if center[tri].sum() != 1:
            raise ValueError("중심선 교차 면 구성을 확인하세요.")
        a, b, c = np.roll(tri, 2 - int(np.argmax(center[tri])))
        if pair[a] != b:
            raise ValueError("대칭 경계가 아닌 교차 면입니다.")
        if a in diamonds:
            raise ValueError("중복된 중심선 교차 모서리입니다.")
        diamonds[a] = c
    for a, c in diamonds.items():
        if pair[a] not in diamonds:
            raise ValueError("중심선 맞은편의 면이 없습니다.")
        if x[a] < 0:
            half.append([a, diamonds[pair[a]], c])
    half = np.array(half)
    result = np.vstack([half, pair[half[:, ::-1]]])
    if len(result) != len(faces) or not contacts.closed(result):
        raise ValueError("대칭 연결부가 닫히지 않았습니다.")
    edges = result.ravel() * len(p) + np.roll(result, 1, 1).ravel()
    if len(np.unique(edges)) != len(edges):
        raise ValueError("공유 모서리의 면 방향이 일치하지 않습니다.")
    return p, result


def build(data):
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    _, prim, p, f, _ = part
    q, g = mirror(p, f)
    surface.write_part(model, part, q, g)
    normals = surface.calculate_vertex_normals(q, g)
    for target in prim[display_glb.TARGETS]:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            surface.calculate_vertex_normals(q + delta, g) - normals,
            geometry.GLB_VECTOR_FORMAT,
        )
    return display_glb.compact_model(model)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    data = build((args.source / MODEL).read_bytes())
    p, f = surface.read_part(geometry.parse_binary_model(data, readonly=True), 0)[2:4]
    print(section_review.symmetry(p, f, surface.REFLECTION, surface.PAIR_TOLERANCE))
    args.out.mkdir()
    (args.out / MODEL).write_bytes(data)
