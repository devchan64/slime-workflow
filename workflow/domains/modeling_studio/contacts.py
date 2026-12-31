"""바인드 자세의 부품 쌍별 교차. 의도적 연결부도 제외하지 않고 기준본과 비교한다."""

from itertools import combinations

import numpy as np

from .topology import candidates, dot, intersects

CROSSING = "crossing"
CONTACT = "contact"
CONTAINED = "contained"
MAX_PAIRS = 4096
RAY = np.array([1.0, 0.3713906763541037, 0.6180339887498948])


def inside_closed(point, triangles):
    """닫힌 표면과 교차하지 않는 점에서 반직선을 쏴 홀짝을 센다."""
    a, b, c = triangles.transpose(1, 0, 2)
    u, v = b - a, c - a
    p = np.cross(RAY, v)
    det = dot(u, p)
    ok = abs(det) > 1e-18
    delta = point - a
    q = np.cross(delta, u)
    with np.errstate(divide="ignore", invalid="ignore"):
        x = dot(delta, p) / det
        y = (q @ RAY) / det
        t = dot(v, q) / det
    hits = t[ok & (x >= 0) & (y >= 0) & (x + y <= 1) & (t > 0)]
    return len(np.unique(hits.round(11))) % 2 == 1


def closed(faces):
    edges = np.sort(
        np.vstack([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1
    )
    return bool(np.all(np.unique(edges, axis=0, return_counts=True)[1] == 2))


def straddles(triangles, planes, eps):
    normal = np.cross(planes[:, 1] - planes[:, 0], planes[:, 2] - planes[:, 0])
    heights = dot(triangles - planes[:, :1], normal[:, None])
    tol = eps * np.linalg.norm(normal, axis=1)
    return (heights.min(1) < -tol) & (heights.max(1) > tol)


def pair_contact(first, second):
    low = np.maximum(first[0].min(0), second[0].min(0))
    high = np.minimum(first[0].max(0), second[0].max(0))
    eps = 1e-10
    if np.any(low > high + eps):
        return None
    parts = []
    ids = []
    for points, faces in (first, second):
        tri = points[faces]
        ids.append(
            np.flatnonzero(
                ((tri.max(1) >= low - eps) & (tri.min(1) <= high + eps)).all(1)
            )
        )
        parts.append(tri[ids[-1]])
    hits = through = 0
    sample = None
    split = len(parts[0])
    if split and len(parts[1]):
        for i, j in candidates(np.vstack(parts), eps):
            a, b = np.minimum(i, j), np.maximum(i, j)
            mask = (a < split) & (b >= split)
            if not mask.any():
                continue
            a, b = a[mask], b[mask] - split
            x, y = parts[0][a], parts[1][b]
            k = intersects(x, y, eps)
            if not len(k):
                continue
            crossing = straddles(x[k], y[k], eps) & straddles(y[k], x[k], eps)
            if sample is None or (not through and crossing.any()):
                t = k[np.argmax(crossing)]
                sample = [int(ids[0][a[t]]), int(ids[1][b[t]])]
            hits += len(k)
            through += int(crossing.sum())
    if hits:
        return {
            "kind": CROSSING if through else CONTACT,
            "hits": hits,
            "transverse": through,
            "faces": sample,
        }
    for index, (inner, outer) in enumerate(((first, second), (second, first))):
        v, f = outer
        point = inner[0][inner[1][0, 0]]
        if (
            np.all(point > v.min(0))
            and np.all(point < v.max(0))
            and closed(f)
            and inside_closed(point, v[f])
        ):
            return {"kind": CONTAINED, "inner": index, "hits": 0}
    return None


def geometry(model):
    transforms = model.calculate_world_transforms()
    parts = []
    for node, _, v, f in model.collect_mesh_parts():
        matrix = transforms[node]
        parts.append((v @ matrix[:3, :3].T + matrix[:3, 3], f.astype(int)))
    return parts


def inspect(parts, selected):
    if len(parts) * (len(parts) - 1) // 2 > MAX_PAIRS:
        raise ValueError("부품 쌍 검사 한도를 초과했습니다.")
    records = []
    for a, b in combinations(range(len(parts)), 2):
        if a not in selected and b not in selected:
            continue
        contact = pair_contact(parts[a], parts[b])
        if contact:
            records.append({"parts": [a, b], **contact})
    return records


def compare(before, after, selected):
    old = geometry(before)
    new = geometry(after)
    baseline = inspect(old, selected)
    modified = {
        i
        for i in selected
        if not all(np.array_equal(x, y) for x, y in zip(old[i], new[i]))
    }
    current = inspect(new, selected) if modified else baseline
    known = {tuple(row["parts"]) for row in baseline if row["kind"] != CONTACT}
    added = [
        row["parts"]
        for row in current
        if row["kind"] != CONTACT and tuple(row["parts"]) not in known
    ]
    return {"before": baseline, "after": current, "newPenetrations": added}
