"""r27.214의 귀 아래와 목을 국소 이차 곡면으로 다듬는다."""

import argparse
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from scripts.ear_primary_stage import MODEL
from scripts.head_reference_brows import display_glb, fit, geometry, surface
from scripts.head_reference_eyes import LID_END
from workflow.domains.modeling_studio import topology


def constrained_step(points, delta, faces, pair):
    """뒤집히거나 면적이 급감하는 면에서는 대응 정점도 같은 비율로 감쇠한다."""
    local = faces[np.any(delta[faces] != 0, axis=(1, 2))]

    def vectors(p):
        a, b, c = p[local].transpose(1, 0, 2)
        return np.cross(b - a, c - a)

    base = vectors(points)
    for attempt in range(32):
        candidate = points + delta
        new = vectors(candidate)
        bad = (new * base).sum(1) < 0.2 * (base * base).sum(1)
        if not bad.any():
            return candidate
        ids = np.unique(local[bad])
        delta[np.union1d(ids, pair[ids])] *= 0.5 if attempt < 8 else 0
    raise ValueError("목의 면 방향을 유지할 수 없습니다.")


def polish(p, f, count):
    x, y, z = (p * 1000).T
    s = fit.smooth
    w = (
        s((y - 705) / 10)
        * s((782 - y) / 16)
        * s((60 - z) / 20)
        * s((z + 59) / 14)
        * s((69 - abs(x)) / 10)
        * s((abs(x) - 16) / 15)
    )
    # 정면 적층 두상에서 눈꺼풀 이후 정점은 입술·구강 루프와 끝점이다.
    w[LID_END:] = 0
    xyz = p * 1000
    tree = cKDTree(xyz)
    ref = np.array([-1, 1, 1])
    d, pair = tree.query(xyz * ref)
    if (
        type(count) is not int
        or not 1 <= count <= 3
        or not w.any()
        or d.max() > 1e-6
        or not np.array_equal(pair[pair], np.arange(len(p)))
    ):
        raise ValueError("좌우 대칭과 평활 횟수를 확인하세요.")
    q = xyz.copy()
    for _ in range(count):
        tree = cKDTree(q)
        n = surface.calculate_vertex_normals(q, f)
        delta = np.zeros_like(q)
        for i in np.flatnonzero((w > 0) & (x >= 0)):
            ids = [j for j in tree.query_ball_point(q[i], 19) if j < LID_END]
            a = q[ids] - q[i]
            u = np.cross(n[i], np.eye(3)[np.argmin(abs(n[i]))])
            u /= np.linalg.norm(u)
            v = np.cross(n[i], u)
            b, c = a @ u, a @ v
            basis = np.column_stack((np.ones(len(a)), b, c, b * b, b * c, c * c))
            weight = (1 - np.linalg.norm(a, axis=1) / 19) * s(
                (n[ids] @ n[i] - 0.1) / 0.65
            )
            coeff, _, rank, _ = np.linalg.lstsq(
                basis * weight[:, None], (a @ n[i]) * weight, rcond=None
            )
            if rank == 6:
                delta[i] = n[i] * np.clip(coeff[0], -1, 1) * w[i]
                delta[pair[i]] = delta[i] * ref
        delta[x == 0, 0] = 0
        q = constrained_step(q, delta, f, pair)
    fit.region_transfer.verify(p, q / 1000, f, [])
    return q / 1000


def build(data, count, *, smoother=polish):
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    _, prim, p, f, _ = part
    q = smoother(p, f, count)
    if smoother is polish and not np.array_equal(q[LID_END:].astype(np.float32), p[LID_END:]):
        raise ValueError("입술과 구강 영역 이동을 확인하세요.")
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
    if not np.array_equal(points, q.astype(np.float32)):
        raise ValueError("저장된 두상 좌표가 평활 결과와 다릅니다.")
    if topology.self_intersections(points, faces)["count"]:
        raise ValueError("목 평활 후 자기 교차가 발생했습니다.")
    return blob


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--count", type=int, default=1)
    args = parser.parse_args()
    data = build((args.source / MODEL).read_bytes(), args.count)
    args.out.mkdir()
    (args.out / MODEL).write_bytes(data)
