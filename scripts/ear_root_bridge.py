"""귀 뿌리에서 절개선까지 연결 면을 연장한다. 두상과 정점 인덱스를 공유하지 않는다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.sparse import csr_matrix
from scipy.spatial.distance import cdist

from scripts import ear_primary_stage as stage


def boundary(points, faces):
    """음의 X 반공간에서 면 방향을 따른 단일 경계 순서를 복원한다."""
    directed = np.vstack([faces[:, [i, (i + 1) % 3]] for i in range(3)])
    _, first, count = np.unique(
        np.sort(directed, axis=1), axis=0, return_counts=True, return_index=True
    )
    edges = directed[first[count == 1]]
    edges = edges[(points[edges, 0] < 0).all(axis=1)]
    links = dict(edges.tolist())
    if not links or len(links) != len(edges) or links.keys() != set(links.values()):
        raise ValueError("경계가 닫히지 않았습니다.")
    loop = [next(iter(links))]
    while links[loop[-1]] != loop[0]:
        loop.append(links[loop[-1]])
    if len(loop) != len(links):
        raise ValueError("여러 경계가 있습니다.")
    return np.asarray(loop)


def strip(a, b):
    """닫힌 두 경계의 순서를 유지하며 연결선 길이 제곱의 합을 최소화한다."""
    n, m = len(a), len(b)
    distances = cdist(a, b, "sqeuclidean")
    first, second = np.unravel_index(distances.argmin(), distances.shape)
    i = (np.arange(n + 1) + first) % n
    j = (np.arange(m + 1) + second) % m
    costs = distances[np.ix_(i, j)]
    acc = np.full((n + 2, m + 2), np.inf)
    acc[0, 1] = 0.0
    for row in range(n + 1):
        for col in range(m + 1):
            acc[row + 1, col + 1] = costs[row, col] + min(
                acc[row, col + 1], acc[row + 1, col]
            )
    faces = []
    while n or m:
        if n and (not m or acc[n, m + 1] < acc[n + 1, m]):
            faces.append([i[n], i[n - 1], len(a) + j[m]])
            n -= 1
        else:
            faces.append([i[n], len(a) + j[m - 1], len(a) + j[m]])
            m -= 1
    return np.array(faces)


def bridge(head, ear):
    p, f = ear
    outer = boundary(*ear)
    target = head[0][boundary(*head)[::-1]]
    mapping = np.r_[outer, len(p) + np.arange(len(target))]
    patch = mapping[strip(p[outer], target)]
    return np.vstack([p, target]), np.vstack([f, patch])


def fair(head, left, ids):
    v, g = left
    q = v.copy()
    for grid in ids:
        q[grid] = gaussian_filter1d(v[grid], 1.65, axis=0, mode="nearest")
    p, f = bridge(head, (q, g))
    fixed = len(p)
    patch = f[len(g) :]
    for _ in range(3):
        edges, counts, _ = stage.surface.edge_table(patch)
        mid = edges[
            (counts == 2)
            & (np.linalg.norm(p[edges[:, 0]] - p[edges[:, 1]], axis=1) > 0.0016)
        ]
        mapping = {tuple(row): len(p) + j for j, row in enumerate(mid)}
        p = np.vstack([p, p[mid].mean(1)])
        faces = []
        for tri in patch:
            a, b, c = tri
            mids = [
                mapping.get(tuple(sorted(pair))) for pair in [(a, b), (b, c), (c, a)]
            ]
            k = sum(x is not None for x in mids)
            if k == 0:
                faces.append(tri)
                continue
            if k == 3:
                x, y, z = mids
                faces.extend([(a, x, z), (b, y, x), (c, z, y), (x, y, z)])
            else:
                j = next(
                    j for j in range(3) if mids[j] is not None and mids[j - 1] is None
                )
                a, b, c = np.roll(tri, -j)
                x, y = mids[j], mids[(j + 1) % 3]
                faces.append((a, x, c))
                if k == 1:
                    faces.append((x, b, c))
                else:
                    faces.extend([(x, b, y), (y, c, x)])
        patch = np.array(faces)
    edges, counts, _ = stage.surface.edge_table(patch)
    pairs = np.vstack([edges, edges[:, ::-1]])
    m = csr_matrix((np.ones(len(pairs)), pairs.T), shape=(len(p), len(p)))
    degree = np.maximum(1, m.sum(1).A)
    for _ in range(20):
        avg = m @ p / degree
        p[fixed:] = 0.55 * p[fixed:] + 0.45 * avg[fixed:]
    return p, np.vstack([g, patch])


def run(root, source, out, publish_review):
    views = json.loads(
        (root / stage.review.trial.INPUTS / stage.review.trial.VIEWS).read_text()
    )
    head, left, _, _ = stage.inspect((source / stage.MODEL).read_bytes())
    p, f = bridge(head, left)
    blob = stage.assemble(stage.head_model(root), p, f)
    head, left, right, metrics = stage.inspect(blob)
    metrics["seam"] = stage.ear_seam.inspect([head, left, right])
    print(metrics, flush=True)
    if (
        not stage.ear_seam.aligned(metrics["seam"])
        or np.any(metrics["intersections"])
        or metrics["symmetryMm"] > 1e-4
    ):
        raise ValueError("연결부 검사 실패")
    panel, scores = stage.compare(root, views, (head, left, right))
    metrics["views"] = scores
    metrics["source"] = source.name
    print(scores)
    out.mkdir(exist_ok=False)
    (out / stage.MODEL).write_bytes(blob)
    panel.save(out / stage.CHART)
    (out / stage.METRICS).write_text(json.dumps(metrics, indent=2))
    if publish_review:
        stage.register(root, out, scores)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--publish-review", action="store_true")
    run(**vars(parser.parse_args()))
