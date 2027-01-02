"""r27.235 양쪽 귀의 미세 요철을 완화하고 이개강 전면의 급한 능선을 둥글게 다듬는다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

from scripts import head_helix_shear as helix
from scripts.head_reference_brows import fit

SOURCE_HASH = "e9cf3d4f640334877422a5417f1566b6d1ce95b7c9029142b8f087da5d72e466"
MIRROR = np.array([-1, 1, 1])


def influence(p):
    x, y, z = p.T * 1000
    h = abs(x)
    s = fit.smooth
    zone = s((h - 67) / 9) * s((y - 781) / 11) * s((851 - y) / 9) * s((-z - 1) / 9)
    bowl = np.exp(-(((y - 816) / 12) ** 2) - ((z + 19) / 9) ** 2 - ((h - 77) / 8) ** 2)
    return zone * (0.34 + 0.66 * bowl)


def normals(p, f):
    a, b, c = p[f].transpose(1, 0, 2)
    return np.cross(b - a, c - a)


def fair(points, faces, passes):
    if type(passes) is not int or not 1 <= passes <= 64:
        raise ValueError("평활 횟수는 1~64 사이 정수여야 합니다.")
    w = influence(points)
    ids = np.flatnonzero(w)
    local = faces[w[faces].any(1)]
    dist, pair = cKDTree(points).query(points * MIRROR)
    if (
        not len(ids)
        or dist[ids].max() > 1e-7
        or not np.array_equal(pair[pair[ids]], ids)
    ):
        raise ValueError("좌우 귀의 대응 정점을 확인하세요.")
    a, b = local.ravel(), np.roll(local, 1, 1).ravel()
    edges = np.sort(np.stack([a, b], axis=1))
    _, idx, counts = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    sequence = np.argsort(idx.ravel()) // 3
    ends = np.cumsum(counts)[counts == 2]
    left, right = sequence[ends - 1], sequence[ends - 2]
    # 면 법선을 주변 면에 맞추되 기존 삼각형의 크기와 연결은 유지한다.
    membership = csr_matrix(
        (np.ones(len(a)), (a, np.arange(len(a)) // 3)), shape=(len(points), len(local))
    )
    adjacency = membership.T @ membership
    adjacency.data[:] = 1
    centers = np.arange(len(local)).repeat(3)

    def unit(n):
        return n / np.linalg.norm(n, axis=1)[:, None]

    def cosine(n):
        return (n[left] * n[right]).sum(1)

    q = points.copy()
    base = normals(points, local)
    area = np.linalg.norm(base, axis=1)
    lower = cosine(unit(base)) - 0.01
    for _ in range(passes):
        delta = np.zeros_like(q)
        face = normals(q, local)
        target = unit(adjacency @ face)
        distance = ((q[local].mean(1)[centers] - q[a]) * target[centers]).sum(1)
        adjustment = target[centers] * distance[:, None]
        summed = np.zeros_like(q)
        np.add.at(summed, a, adjustment)
        delta[ids] = 0.65 * w[ids, None] * summed[ids] / membership[ids].sum(1).A
        delta[ids, 0] *= fit.smooth((96 - abs(points[ids, 0]) * 1000) / 4)
        delta[ids] = (delta[ids] + delta[pair[ids]] * MIRROR) / 2
        for attempt in range(10):
            n = normals(q + delta, local)
            bad = (n * base).sum(1) < 0.62 * np.linalg.norm(n, axis=1) * area
            bad |= np.linalg.norm(n, axis=1) < 0.2 * area
            steep = cosine(unit(n)) < lower
            bad[left[steep]] = True
            bad[right[steep]] = True
            if not bad.any():
                q += delta
                break
            blocked = np.unique(local[bad])
            delta[np.union1d(blocked, pair[blocked])] *= 0.4 if attempt < 6 else 0
        else:
            raise ValueError("귀 표면의 삼각형 방향을 유지할 수 없습니다.")
    fit.region_transfer.verify(points, q, faces, [])
    return q


def widen(points, amount):
    """이주를 전방으로 옮기고 그 뒤 이개강 바닥을 완만하게 낮춘다. 좌우 단면에 같은 변형을 쓴다."""
    if not 0 <= amount <= 3:
        raise ValueError("이주 이동 범위를 확인하세요.")
    q = points.copy()
    x, y, z = points.T * 1000
    s = fit.smooth
    h = abs(x)
    region = s((h - 60) / 10) * s((88 - h) / 10)
    t = region * np.exp(-(((y - 813) / 9) ** 2) - ((z + 17) / 7) ** 2)
    q[:, 2] += amount * 0.0002 * t
    bowl = region * np.exp(-(((y - 810) / 7) ** 2) - ((z + 18) / 5) ** 2)
    blend = region * np.exp(-(((y - 812) / 12) ** 4) - ((z + 18) / 8) ** 4)
    target = 74.0 - 4 * bowl + 0.10 * (y - 813) - 0.23 * (z + 18)
    q[:, 0] += np.sign(x) * 0.001 * (amount / 4) * blend * (target - h)
    return q


def build(data, passes, amount=0):
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.235 원본을 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    q = widen(fair(part[2], part[3], passes), amount)
    fit.region_transfer.verify(part[2], q, part[3], [])
    return helix.encode(model, part, q, 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--passes", type=int, default=12)
    parser.add_argument("--advance", type=float, default=0)
    args = parser.parse_args()
    blob = build((args.source / helix.MODEL).read_bytes(), args.passes, args.advance)
    args.out.mkdir()
    (args.out / helix.MODEL).write_bytes(blob)
