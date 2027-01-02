"""r27.255의 정면 기본 시선과 구형 안구를 유지하며 좌우 간격과 깊이를 조정한다."""

from hashlib import sha256

import numpy as np

from scripts import head_socket_depth as socket
from scripts.head_lid_seal import STRIP_SIZE, update

SOURCE_HASH = "1fbfaa4f7f8dfe473ecf5fa2c252274911d35df162c19d5a9c367dc64834ee5b"


def shift(points, outward, recess, skin):
    xyz = points * 1000
    sign = np.sign(xyz[:, 0])
    delta = np.column_stack(
        [sign * outward, np.zeros(len(points)), np.full(len(points), -recess)]
    )
    if skin:
        center = np.column_stack(
            [sign * 33.5, np.full(len(points), 829.8), np.full(len(points), 48.75)]
        )
        weight = socket.fit.smooth(
            (41 - np.linalg.norm(xyz - center, axis=1)) / 15
        ) * socket.fit.smooth((abs(xyz[:, 0]) - 3) / 10)
        blend = socket.fit.smooth((xyz[:, 2] - 48) / 12)
        delta[:, 0] *= 1 - 0.62 * blend
        delta[:, 2] *= 1 - 0.40 * blend
        delta *= weight[:, None]
    return points + delta * 0.001


def build(data, outward, recess):
    if (
        sha256(data).hexdigest() != SOURCE_HASH
        or not 0 <= outward <= 3
        or not 0 <= recess <= 5
    ):
        raise ValueError("r27.255 원본과 안구 이동 범위를 확인하세요.")
    model = socket.geometry.parse_binary_model(data)
    roots = socket.face_motion_review.lash_indices(
        socket.face_motion_review.pose(model, np.zeros(8))[0]
    )
    for i in socket.PARTS:
        part = socket.surface.read_part(model, i)
        _, prim, p, f, _ = part
        q = shift(p, outward, recess, i == 0)
        if i == 0:
            skin_shift = q - p
        elif i >= 8:
            q = p + np.repeat(skin_shift[roots[i - 8]], STRIP_SIZE, axis=0)
        socket.fit.region_transfer.verify(p, q, f, [])
        socket.surface.write_part(model, part, q, f)
        if i == 0:
            closed_shift = skin_shift.copy()
            for index, t in enumerate(prim[socket.display_glb.TARGETS]):
                delta = model.read_accessor_values(
                    t[socket.geometry.VERTEX_POSITION_FIELD]
                )
                posed = p + delta
                moved = shift(posed, outward, recess, True)
                socket.fit.region_transfer.verify(posed, moved, f, [])
                if index < 2:
                    closed_shift += moved - posed - skin_shift
                update(model, t, q, f, moved)
        elif i >= 8:
            (target,) = prim[socket.display_glb.TARGETS]
            closed = p + model.read_accessor_values(
                target[socket.geometry.VERTEX_POSITION_FIELD]
            )
            update(
                model,
                target,
                q,
                f,
                closed + np.repeat(closed_shift[roots[i - 8]], STRIP_SIZE, axis=0),
            )
    socket.move_pivots(model, recess, inward_mm=-outward)
    blob = socket.display_glb.compact_model(model)
    saved = socket.geometry.parse_binary_model(blob, readonly=True)
    socket.clearance(saved)
    neutral, _ = socket.face_motion_review.pose(saved, np.zeros(8))
    socket.face_motion_review.lash_indices(neutral)
    return blob
