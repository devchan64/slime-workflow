"""정면 폭과 귀 뿌리를 고정하고 외측 이륜의 전후 기울기를 대칭 조절한다."""

import argparse
from pathlib import Path

import numpy as np

from scripts.ear_primary_stage import MODEL
from scripts.head_reference_brows import display_glb, geometry, surface

ROOT_MM = 77
BLEND_MM = 4
RIM_MM = 94


def shear(points, advance_mm):
    """단면마다 동일량을 이동해 전후 두께를 보존한다. 입력 단위는 m이다."""
    if not np.isfinite(advance_mm) or abs(advance_mm) > 18:
        raise ValueError("이륜 이동량은 ±18mm 이내여야 합니다.")
    distance = np.maximum(np.abs(points[:, 0]) * 1000 - ROOT_MM, 0)
    blend = np.minimum(distance, BLEND_MM)
    ramp = distance - blend + blend**2 / (2 * BLEND_MM)
    result = points.copy()
    result[:, 2] += 0.001 * advance_mm * ramp / (RIM_MM - ROOT_MM - BLEND_MM / 2)
    return result


def fair_rim(p, f, depth_mm=0.65, passes=8):
    return next(rim_candidates(p, f, (passes,), depth_mm))[1]


def rim_candidates(p, f, checkpoints, depth_mm=0.65):
    """귀 뒤쪽 중간 높이만 보강하고 매 단계에서 원래 면 방향을 보존한다."""
    from scipy.sparse import csr_matrix
    from scipy.spatial import cKDTree

    from scripts.head_reference_brows import fit

    if (
        not checkpoints
        or any(type(k) is not int or not 0 <= k <= 64 for k in checkpoints)
        or list(checkpoints) != sorted(set(checkpoints))
    ):
        raise ValueError("평활 횟수를 0~64 범위의 오름차순으로 지정하세요.")
    passes = checkpoints[-1]
    x, y, z = (p * 1000).T
    s = fit.smooth
    w = s((abs(x) - 75) / 8) * s((y - 781) / 14) * s((848 - y) / 7) * s((-z - 6) / 10)
    idx = np.flatnonzero(w)
    local = f[(w[f] > 0).any(1)]
    a, b = f.ravel(), np.roll(f, 1, 1).ravel()
    graph = csr_matrix(
        (1 / np.linalg.norm(p[a] - p[b], axis=1), (a, b)), shape=(len(p), len(p))
    )
    rows = graph[idx]
    rows = rows.multiply(1 / rows.sum(axis=1).A).tocsr()
    ref = np.array([-1, 1, 1])
    d, pair = cKDTree(p).query(p * ref)
    if d.max() > 1e-7 or not np.array_equal(pair[pair], np.arange(len(p))):
        raise ValueError("대칭 정점 쌍이 필요합니다.")

    def vectors(points):
        a, b, c = points[local].transpose(1, 0, 2)
        return np.cross(b - a, c - a)

    base = vectors(p)
    # 같은 모서리를 공유하는 두 면의 각도가 기존보다 급격히 커지지 않도록 제한한다.
    edges = np.sort(
        np.column_stack([local.ravel(), np.roll(local, 1, 1).ravel()]), axis=1
    )
    order = np.lexsort(edges.T)
    adjacent = np.flatnonzero((edges[order[1:]] == edges[order[:-1]]).all(axis=1))
    left, right = order[adjacent] // 3, order[adjacent + 1] // 3

    def cosines(normals):
        unit = normals / np.maximum(
            np.linalg.norm(normals, axis=1, keepdims=True), 1e-20
        )
        return (unit[left] * unit[right]).sum(1)

    lower = cosines(base) - 0.012
    q = p.copy()
    for i in range(passes + 1):
        delta = np.zeros_like(p)
        if i == 0:
            delta[:, 2] = (
                -depth_mm
                * 0.001
                * w
                * s((-z - 25) / 15)
                * s((843 - y) / 15)
                * s((y - 796) / 10)
            )
        else:
            delta[idx] = 0.42 * w[idx, None] * (rows @ q - q[idx])
            delta[:, 0] *= s((96 - abs(x)) / 4)
        delta[idx] = (delta[idx] + delta[pair[idx]] * ref) / 2
        prev = vectors(q)
        for attempt in range(40):
            candidate = q + delta
            normal = vectors(candidate)
            bad = ((normal * base).sum(1) <= 0) | ((normal * prev).sum(1) <= 0)
            bad |= (normal * base).sum(1) < 0.988 * np.linalg.norm(
                normal, axis=1
            ) * np.linalg.norm(base, axis=1)
            steep = (cosines(normal) < lower) & (i > 0)
            bad[left[steep]] = True
            bad[right[steep]] = True
            if not bad.any():
                if i == 0:
                    lower = cosines(normal) - 0.012
                q = candidate
                break
            blocked = np.unique(local[bad])
            delta[np.union1d(blocked, pair[blocked])] *= 0.45 if attempt < 6 else 0
        else:
            raise ValueError("이륜의 면 방향을 유지할 수 없습니다.")
        if i in checkpoints:
            fit.region_transfer.verify(p, q, f, [])
            yield i, q.copy()


def expression_delta(points, delta, advance_mm):
    """중립과 표정에 공통 적용된 평활 이동을 표정 변위에서 제외한다."""
    return shear(points + delta, advance_mm) - shear(points, advance_mm)


def prepare(data, advance_mm):
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    p = part[2]
    moving = p[abs(p[:, 0]) * 1000 > ROOT_MM] * 1000
    if (
        not len(moving)
        or moving[:, 1].min() < 780
        or moving[:, 1].max() > 850
        or moving[:, 2].max() > 0
    ):
        raise ValueError("두상 좌표계에서 귀 이외의 영역이 포함됩니다.")
    return model, part, shear(p, advance_mm)


def build(data, advance_mm, fair=False):
    model, part, q = prepare(data, advance_mm)
    f = part[3]
    if fair:
        q = fair_rim(q, f)
    return encode(model, part, q, advance_mm)


def check_static_ears(points, delta):
    """이 두상 템플릿에서는 입·눈 표정이 움직이는 귀를 포함하지 않는다."""
    if np.any(np.abs(delta[np.abs(points[:, 0]) > 0.075]) > 1e-7):
        raise ValueError("귀에 표정 변위가 섞였습니다.")


def encode(model, part, q, advance_mm):
    _, prim, p, f, _ = part
    surface.write_part(model, part, q, f)
    normals = surface.calculate_vertex_normals(q, f)
    for target in prim[display_glb.TARGETS]:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        moved = expression_delta(p, delta, advance_mm)
        check_static_ears(p, moved)
        target[geometry.VERTEX_POSITION_FIELD] = model.append_accessor_values(
            moved, geometry.GLB_VECTOR_FORMAT
        )
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            surface.calculate_vertex_normals(q + moved, f) - normals,
            geometry.GLB_VECTOR_FORMAT,
        )
    return display_glb.compact_model(model)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("advance_mm", type=float)
    parser.add_argument("--fair", action="store_true")
    args = parser.parse_args()
    blob = build((args.source / MODEL).read_bytes(), args.advance_mm, args.fair)
    args.out.mkdir(exist_ok=False)
    (args.out / MODEL).write_bytes(blob)
