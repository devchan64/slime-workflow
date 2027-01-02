"""열린 눈과 뿌리를 고정하고 폐안 시 속눈썹 끝의 하향 곡률을 조절한다."""

import argparse
from pathlib import Path

import numpy as np

from scripts.ear_primary_stage import MODEL
from workflow.domains.modeling_studio import (
    display_glb,
    geometry,
    replay_lashes,
    surface,
    topology,
)

STRIP_SIZE = 12
LASH_PARTS = (8, 9)


def lower_tips(closed, drop_mm, bow_mm=0.0):
    if not 0 <= drop_mm <= 4 or not -2 <= bow_mm <= 2 or len(closed) % STRIP_SIZE:
        raise ValueError("폐안 하강량과 속눈썹 단면을 확인하세요.")
    q = closed.copy().reshape(-1, STRIP_SIZE, 3)
    v = np.linspace(0, 1, 6)
    v = np.r_[v, v[::-1]]
    u = np.linspace(0, 1, len(q))
    taper = np.sin(np.pi * u) ** 0.8
    # 눈꼬리의 짧고 비스듬한 단면은 과도하게 휘면 서로 교차한다.
    q[:, :, 1] -= (
        0.001
        * taper[:, None]
        * v
        * (
            drop_mm * (1.25 - 0.25 * v)
            + 4 * bow_mm * (1 - v) * np.clip((0.94 - u[:, None]) / 0.18, 0, 1)
        )
    )
    return q.reshape(-1, 3)


def verify_strip(points, delta, faces):
    """저장된 모프의 101개 자세를 검사한다. 연속 구간의 무교차 보장은 아니다."""
    for step in range(101):
        if topology.self_intersections(points + delta * (step / 100), faces)["count"]:
            raise ValueError(f"속눈썹 자기 교차 발생 (폐안 {step}%)")


def build(data, drop_mm, bow_mm=0.0):
    model = geometry.parse_binary_model(data)
    for index, label in zip(LASH_PARTS, replay_lashes.LABELS, strict=True):
        node, prim, p, f, _ = surface.read_part(model, index)
        if node != model.names[label]:
            raise ValueError("독립 속눈썹의 순서를 확인하세요.")
        (target,) = prim[display_glb.TARGETS]
        closed = p + model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        moved = lower_tips(closed, drop_mm, bow_mm)
        target[geometry.VERTEX_POSITION_FIELD] = model.append_accessor_values(
            moved - p, geometry.GLB_VECTOR_FORMAT
        )
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            surface.calculate_vertex_normals(moved, f)
            - surface.calculate_vertex_normals(p, f),
            geometry.GLB_VECTOR_FORMAT,
        )
    blob = display_glb.compact_model(model)
    saved = geometry.parse_binary_model(blob, readonly=True)
    for index in LASH_PARTS:
        _, prim, points, faces, _ = surface.read_part(saved, index)
        (target,) = prim[display_glb.TARGETS]
        verify_strip(
            points,
            saved.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD]),
            faces,
        )
    return blob


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("drop_mm", type=float)
    parser.add_argument("--bow-mm", type=float, default=0.0)
    args = parser.parse_args()
    data = build((args.source / MODEL).read_bytes(), args.drop_mm, args.bow_mm)
    args.out.mkdir()
    (args.out / MODEL).write_bytes(data)
