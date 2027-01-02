"""r27.226의 홍채 폭과 본 축을 유지하며 구형 안구와 안와의 반경을 함께 변경한다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np

from scripts.head_lid_seal import (
    MODEL,
    STRIP_SIZE,
    clearance,
    display_glb,
    face_motion_review,
    fit,
    geometry,
    surface,
    update,
)
from scripts.head_socket_depth import move_pivots
from workflow.domains.modeling_studio import replay_lashes

SOURCE_HASH = "718d487deb82305b4d3109a199bcf316b376b05e1a20d3b953ca903f86ada12a"
CENTER = np.array([34.3, 829.8, 49.4])
RADIUS = 19.0


def expand(p, extra, recess, inward=0):
    """앞쪽 홍채의 XY 투영은 고정하고 흰자에서 새 구면으로 이어 붙인다."""
    center = CENTER * np.array([np.sign(p[0, 0]), 1, 1])
    offset = 1000 * p - center
    unit = offset / np.linalg.norm(offset, axis=1)[:, None]
    radius = RADIUS + extra
    q = unit * radius
    front = offset[:, 2] > 0
    ring = np.linalg.norm(offset[front, :2], axis=1)
    weight = fit.smooth((ring - 11) / 6)
    q[front, :2] = offset[front, :2] * (1 + extra / RADIUS * weight[:, None])
    q[front, 2] = np.sqrt(np.maximum(0, radius**2 - np.sum(q[front, :2] ** 2, axis=1)))
    return (q + center - [np.sign(center[0]) * inward, 0, recess]) * 0.001


def socket(p, extra, recess, inward=0):
    center = np.tile(CENTER, (len(p), 1))
    center[:, 0] *= np.where(p[:, 0] < 0, -1, 1)
    center[:, 2] -= recess
    center[:, 0] -= np.sign(center[:, 0]) * inward
    delta = p * 1000 - center
    r = np.linalg.norm(delta, axis=1)
    if np.any(r <= 0):
        raise ValueError("안구 중심에 안와 정점이 있습니다.")
    gap = RADIUS + extra + 0.64 - r
    lift = 0.32 * np.logaddexp(0, gap / 0.32)
    lift[gap < -2] = 0
    return p + 0.001 * delta * (lift / r)[:, None]


def build(data, extra, recess, inward=0):
    if (
        hashlib.sha256(data).hexdigest() != SOURCE_HASH
        or not 0 < extra <= 1.5
        or not 0 <= recess <= extra
        or not 0 <= inward <= extra
    ):
        raise ValueError("r27.226 원본과 안구 확대량 및 후퇴량을 확인하세요.")
    m = geometry.parse_binary_model(data)
    parts = [surface.read_part(m, i) for i in range(10)]
    roots = face_motion_review.lash_indices([item[2:4] for item in parts])
    _, prim, p, f, _ = parts[0]
    q = socket(p, extra, recess, inward)
    fit.region_transfer.verify(p, q, f, [])
    surface.write_part(m, parts[0], q, f)
    for target in prim[display_glb.TARGETS]:
        delta = m.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        posed = socket(p + delta, extra, recess, inward)
        fit.region_transfer.verify(p + delta, posed, f, [])
        update(m, target, q, f, posed)
    for i, ids in enumerate(roots, 8):
        _, lash, a, b, _ = parts[i]
        moved = a + np.repeat((q - p)[ids], STRIP_SIZE, axis=0)
        surface.write_part(m, parts[i], moved, b)
        (target,) = lash[display_glb.TARGETS]
        closed = a + m.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        anchors = (closed[::STRIP_SIZE] + closed[STRIP_SIZE - 1 :: STRIP_SIZE]) / 2
        anchors[:, 2] -= 0.001 * replay_lashes.ROOT_GAP_MM
        closed += np.repeat(
            socket(anchors, extra, recess, inward) - anchors, STRIP_SIZE, axis=0
        )
        update(m, target, moved, b, closed)
    for part in parts[1:3]:
        surface.write_part(m, part, expand(part[2], extra, recess, inward), part[3])
    move_pivots(m, recess, inward_mm=inward)
    blob = display_glb.compact_model(m)
    saved = geometry.parse_binary_model(blob, readonly=True)
    clearance(saved)
    face_motion_review.lash_indices(face_motion_review.pose(saved, np.zeros(8))[0])
    return blob


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--extra", type=float, default=0.8)
    parser.add_argument("--recess", type=float, default=0.65)
    parser.add_argument("--inward", type=float, default=0.8)
    args = parser.parse_args()
    blob = build(
        (args.source / MODEL).read_bytes(), args.extra, args.recess, args.inward
    )
    args.out.mkdir()
    (args.out / MODEL).write_bytes(blob)
