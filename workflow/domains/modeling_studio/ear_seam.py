"""미접합 귀와 두상 경계의 위치 대응을 확인한다."""

import numpy as np
from scipy.spatial import cKDTree

from . import contacts, surface, topology

SIDES = {1: "Ear_L", -1: "Ear_R"}
TOLERANCE = 1e-7


def boundary(part):
    vertices, faces = part
    edges, counts, _ = surface.edge_table(faces)
    return vertices[np.unique(edges[counts == 1])]


def inspect(parts):
    """경계의 일대일 대응과 두상 전체 절개선의 누락 여부를 검사한다."""
    head = boundary(parts[0])
    ears = np.vstack([boundary(part) for part in parts[-2:]])
    if not len(ears) or not len(head):
        raise ValueError("미접합 귀와 두상의 절개선을 확인하세요.")
    distance, indices = cKDTree(head).query(ears)
    return {
        "gapMm": float(distance.max() * 1000),
        "matched": len(np.unique(indices)),
        "earVertices": len(ears),
        "headVertices": len(head),
    }


def seam_hits(head, points, faces):
    """검사용 대응 번호만 공유한다. 두 메시의 정점과 인덱스는 수정하지 않는다."""
    skin, triangles = head

    def rim_ids(indices):
        edges, counts, _ = surface.edge_table(indices)
        return np.unique(edges[counts == 1])

    head_ids = rim_ids(triangles)
    ids = rim_ids(faces)
    distance, matches = cKDTree(skin[head_ids]).query(points[ids])
    labels = np.arange(len(points)) + len(skin)
    tested = points.copy()
    if len(ids) and distance.max() <= TOLERANCE and len(np.unique(matches)) == len(ids):
        labels[ids] = head_ids[matches]
        tested[ids] = skin[labels[ids]]
    eps = 1e-10
    first = skin[triangles]
    near = (
        (first.max(1) >= tested.min(0) - eps) & (first.min(1) <= tested.max(0) + eps)
    ).all(1)
    first = first[near]
    second = tested[faces]
    if not len(first):
        return 0
    pairs = contacts.cross_candidates(first, second, eps)
    result = topology._inspect_pairs(
        np.vstack([first, second]),
        np.vstack([triangles[near], labels[faces]]),
        eps,
        pairs,
    )
    return result["count"]


def aligned(seam):
    return (
        seam["matched"] == seam["earVertices"] == seam["headVertices"]
        and 0 <= seam["gapMm"] <= TOLERANCE * 1000
    )
