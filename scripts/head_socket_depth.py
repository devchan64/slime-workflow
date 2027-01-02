"""r27.219와 r27.269의 눈과 안와를 함께 이동해 정면 눈매를 유지하며 사선의 위치를 맞춘다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np

from scripts.head_upper_arch import (
    EYE_HEIGHT_MM,
    MODEL,
    PIVOT_DEPTH_MM,
    clearance,
    display_glb,
    face_motion_review,
    fit,
    geometry,
    surface,
)
from workflow.domains.modeling_studio import ocular_rig, replay_gaze

SOURCE_HASH = "8b2c5a36a734a5fdede91923bbe5e5e4b8ef0b272fd3b8308826ba436df1228a"
RESTORED_EYE_HASH = "291897e5978fb3b27b1eac55daf57539a63514239b666581360248d4a689c7a0"
HALF_SPACING_MM = 34.5
PARTS = (0, 1, 2, 8, 9)


def shift(points, mm):
    """구면과 눈꺼풀 안쪽을 함께 옮기고 코 중심선과 두상 외곽은 고정한다."""
    x, y, z = (points * 1000).T
    distance = np.sqrt(
        (abs(x) - HALF_SPACING_MM) ** 2
        + (y - EYE_HEIGHT_MM) ** 2
        + (z - PIVOT_DEPTH_MM) ** 2
    )
    q = points.copy()
    q[:, 2] -= (
        0.001 * mm * fit.smooth((41 - distance) / 15) * fit.smooth((abs(x) - 4) / 11)
    )
    return q


def move_pivots(model, mm, *, inward_mm=0):
    """기준 포즈를 유지하려고 안구 본과 역바인드 행렬을 함께 갱신한다."""
    skin = model.document[ocular_rig.SKINS][0]
    ids = [model.names[name] for name in ocular_rig.BONES]
    if skin[replay_gaze.JOINTS] != ids:
        raise ValueError("안구 본 순서를 확인하세요.")
    matrices = (
        model.read_accessor_values(skin[display_glb.INVERSE_BIND])
        .copy()
        .reshape(-1, 4, 4)
    )
    for i, node in enumerate(ids):
        pivot = model.nodes[node][geometry.NODE_POSITION_FIELD]
        pivot[0] -= np.sign(pivot[0]) * inward_mm * 0.001
        pivot[2] -= mm * 0.001
        matrices[i, 3, :3] = -np.array(pivot)
    skin[display_glb.INVERSE_BIND] = model.append_accessor_values(
        matrices, geometry.GLB_MATRIX_FORMAT
    )


def build(data, mm):
    digest = hashlib.sha256(data).hexdigest()
    if digest == RESTORED_EYE_HASH:
        if not 0 <= mm <= 0.3:
            raise ValueError("r27.269의 검수 범위는 0~0.3mm입니다.")
    elif digest != SOURCE_HASH or not 0 <= mm <= 3:
        raise ValueError("r27.219 원본과 0~3mm 깊이가 필요합니다.")
    model = geometry.parse_binary_model(data)
    for i in PARTS:
        part = surface.read_part(model, i)
        _, prim, p, f, _ = part
        q = shift(p, mm) if i == 0 else p - [0, 0, mm * 0.001]
        fit.region_transfer.verify(p, q, f, [])
        surface.write_part(model, part, q, f)
        if i == 0:
            normals = surface.calculate_vertex_normals(q, f)
            for t in prim[display_glb.TARGETS]:
                delta = model.read_accessor_values(t[geometry.VERTEX_POSITION_FIELD])
                fit.region_transfer.verify(p + delta, q + delta, f, [])
                t[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
                    surface.calculate_vertex_normals(q + delta, f) - normals,
                    geometry.GLB_VECTOR_FORMAT,
                )
    move_pivots(model, mm)
    blob = display_glb.compact_model(model)
    saved = geometry.parse_binary_model(blob, readonly=True)
    clearance(saved)
    neutral, _ = face_motion_review.pose(saved, np.zeros(8))
    face_motion_review.lash_indices(neutral)
    return blob


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--mm", type=float, default=1.6)
    args = parser.parse_args()
    blob = build((args.source / MODEL).read_bytes(), args.mm)
    args.out.mkdir()
    (args.out / MODEL).write_bytes(blob)
