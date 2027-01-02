"""r27.220에서 눈 감기 모프의 접촉면을 맞추고 속눈썹 뿌리를 함께 이동한다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np

from scripts.head_blink_lashes import (
    LASH_PARTS,
    MODEL,
    STRIP_SIZE,
    display_glb,
    geometry,
    surface,
    topology,
)
from scripts.head_reference_eyes import LID_END, LID_START, clearance, fit
from workflow.domains.modeling_studio import face_motion_review

SOURCE_HASH = "e2f98964bf2b208ef03a93a25cc340b32b2f59c7d671c8a638c2fbf168b406ef"
ROWS = 31
WIDTH = 112
BACK = 16
THICKNESS = 0.00045


def seal(points, drop_mm):
    """양쪽이 대칭인 폐안 좌표에서 접촉선만 공통 깊이에 맞추고 가장자리는 유지한다."""
    if not 0 <= drop_mm <= 0.1:
        raise ValueError("안쪽 하강량을 0~0.1mm로 지정하세요.")
    q = points.copy()
    layers = q[LID_START:LID_END].reshape(2, ROWS, WIDTH, 3)
    front = layers[:, BACK - 1 : BACK]
    back = layers[:, BACK : BACK + 1]
    x = abs(front[0, 0, :, 0]) * 1000 - 35
    profile = np.polyval(np.polyfit(x, front[0, 0, :, 2] * 1000, 6), x)
    w = np.r_[np.linspace(0, 1, BACK), np.linspace(1, 0, ROWS - BACK)][None, :, None]
    layers[:, :, :, 2] += w * (profile * 0.001 - front[0, 0, :, 2])
    layers[:, BACK:] += w[:, BACK:, :, None] * (
        front - back - [0, 0.001 * drop_mm, THICKNESS]
    )
    return q


def update(model, target, p, f, closed):
    target[geometry.VERTEX_POSITION_FIELD] = model.append_accessor_values(
        closed - p, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
    )
    target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
        surface.calculate_vertex_normals(closed, f)
        - surface.calculate_vertex_normals(p, f),
        geometry.GLB_VECTOR_FORMAT,
    )


def build(data, drop_mm):
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.220 원본을 확인하세요.")
    model = geometry.parse_binary_model(data)
    parts = [surface.read_part(model, i) for i in range(10)]
    roots = face_motion_review.lash_indices([part[2:4] for part in parts])
    _, prim, p, f, _ = parts[0]
    targets = prim[display_glb.TARGETS][:2]
    changes = [
        model.read_accessor_values(t[geometry.VERTEX_POSITION_FIELD]) for t in targets
    ]
    closed = p + changes[0] + changes[1]
    q = seal(closed, drop_mm)
    fit.region_transfer.verify(closed, q, f, [])
    shift = q - closed
    for target, delta in zip(targets, changes, strict=True):
        active = np.any(delta != 0, axis=1)
        update(model, target, p, f, p + delta + shift * active[:, None])
    for i, ids in zip(LASH_PARTS, roots, strict=True):
        _, prim, base, faces, _ = parts[i]
        (target,) = prim[display_glb.TARGETS]
        moved = (
            base
            + model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
            + np.repeat(shift[ids], STRIP_SIZE, axis=0)
        )
        update(model, target, base, faces, moved)
    blob = display_glb.compact_model(model)
    saved = geometry.parse_binary_model(blob, readonly=True)
    clearance(saved)
    closed_parts, _ = face_motion_review.pose(
        saved, np.array([0, 0, 0, 0, 1, 1, 0, 0], float)
    )
    for index in (0, *LASH_PARTS):
        if topology.self_intersections(*closed_parts[index])["count"]:
            raise ValueError("폐안 후 자기 교차가 발생했습니다.")
    return blob


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--drop-mm", type=float, default=0.075)
    args = parser.parse_args()
    blob = build((args.source / MODEL).read_bytes(), args.drop_mm)
    args.out.mkdir()
    (args.out / MODEL).write_bytes(blob)
