"""복원 귀 기준 두상에서 내안각 윗눈꺼풀의 깊이만 조정한다."""

from hashlib import sha256

import numpy as np

from scripts import head_corner_arc as corner
from scripts.head_ear_repair import SOURCE_HASH


def recess(points, depth_mm):
    """눈꺼풀 부착부와 뒷면 끝을 고정하고 좌우 같은 폭으로 안쪽에 넣는다."""
    if not 0 < depth_mm <= 0.5:
        raise ValueError("내안각 깊이는 0 초과 0.5mm 이하입니다.")
    result = points.copy()
    lids = corner.rim(result)
    x, y, _ = lids[:, corner.arc.BACK - 1].transpose(2, 0, 1) * 1000
    weight = np.exp(-(((abs(x) - 21) / 4) ** 2) - ((y - 829) / 4) ** 2)
    rows = corner.arc.ROWS
    fade = np.sin(np.pi * np.arange(rows) / (rows - 1)) ** 2
    fade[[0, -1]] = 0
    lids[:, :, :, 2] -= depth_mm * 0.001 * weight[:, None] * fade[None, :, None]
    return result


def build(data, depth_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.265의 두상 원본이 필요합니다.")
    from scripts import head_lid_seal as lid

    original = lid.geometry.parse_binary_model(data, readonly=True)
    neutral, _ = lid.face_motion_review.pose(original, np.zeros(8))
    roots = lid.face_motion_review.lash_indices(neutral)
    skin = corner.arc.apply_lid_edit(data, lambda points: recess(points, depth_mm))
    model = lid.geometry.parse_binary_model(skin)
    shift = lid.surface.read_part(model, 0)[2] - lid.surface.read_part(original, 0)[2]
    for index, ids in zip(lid.LASH_PARTS, roots, strict=True):
        part = lid.surface.read_part(model, index)
        _, prim, points, faces, _ = part
        (target,) = prim[lid.display_glb.TARGETS]
        closed = points + model.read_accessor_values(
            target[lid.geometry.VERTEX_POSITION_FIELD]
        )
        moved = points + np.repeat(shift[ids], lid.STRIP_SIZE, axis=0)
        lid.fit.region_transfer.verify(points, moved, faces, [])
        lid.surface.write_part(model, part, moved, faces)
        lid.update(model, target, moved, faces, closed)
    blob = lid.display_glb.compact_model(model)
    saved = lid.geometry.parse_binary_model(blob, readonly=True)
    lid.face_motion_review.lash_indices(
        lid.face_motion_review.pose(saved, np.zeros(8))[0]
    )
    return blob
