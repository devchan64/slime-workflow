"""동일한 귀 모서리에서 양쪽 삼각형의 법선 각도를 비교한다."""

import numpy as np


def shared_edges(faces):
    """경계선과 세 면 이상이 공유하는 모서리를 제외한다."""
    edges = np.sort(faces[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1)
    if not len(edges):
        return edges, np.empty((0, 2), dtype=int)
    order = np.lexsort(edges.T)
    begin = np.flatnonzero(np.r_[True, (np.diff(edges[order], axis=0) != 0).any(1)])
    two = begin[np.diff(np.r_[begin, len(order)]) == 2]
    return edges[order[two]], order[two[:, None] + [0, 1]] // 3


def summarize(points, faces, pairs, edges):
    a, b, c = points[faces].transpose(1, 0, 2)
    normals = np.cross(b - a, c - a)
    length = np.linalg.norm(normals, axis=1)
    valid = (length[pairs] > 1e-14).all(1)
    normals /= np.maximum(length[:, None], 1e-14)
    u, v = normals[pairs[valid]].transpose(1, 0, 2)
    angles = np.degrees(np.arccos(np.clip((u * v).sum(1), -1, 1)))
    return {
        "count": len(angles),
        "degenerate": int((~valid).sum()),
        "p95Deg": float(np.percentile(angles, 95)) if len(angles) else None,
        "maxDeg": float(angles.max()) if len(angles) else None,
        "peakEdge": edges[valid][angles.argmax()].tolist() if len(angles) else None,
    }


def compare_angles(before, after, faces, patches):
    """기준본 음의 X 쪽에서 부위를 고정해 후보의 이동에 따른 표본 변경을 막는다."""
    xyz = before * 1000
    xyz[:, 0] *= -1
    inside = {
        key: np.sum(((xyz - center) / radius) ** 2, axis=1) < 1
        for key, (center, radius) in patches.items()
    }
    local = faces[np.logical_or.reduce(list(inside.values()))[faces].any(1)]
    edges, pairs = shared_edges(local)
    result = {}
    for key, mask in inside.items():
        keep = mask[edges].any(1)
        result[key] = {
            "before": summarize(before, local, pairs[keep], edges[keep]),
            "after": summarize(after, local, pairs[keep], edges[keep]),
        }
    return result
