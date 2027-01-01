"""정면과 앞사선의 가시 정점을 고정하고 표면 거리로 이륜 후연만 늘린다."""

import hashlib
import json

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree

from . import (
    depth_contours,
    facial_detail,
    geometry,
    helix_span,
    lip_profile,
    lobule_join,
    replay_brow,
    replay_lid_fit,
    surface,
    trial_review,
    work_review,
)
from .replay_aperture import smooth

SOURCE = helix_span.SOURCE
DIGEST = helix_span.DIGEST
STAGE = "helixPosterior"
STRENGTH = "helixPosteriorStrength"
FRONT = 0
OBLIQUE = 1
RIDGE = "antihelix"


def local_graph(points, faces, region):
    """경계 바깥 한 겹까지 포함해 접힌 귀의 앞뒷면 사이를 건너뛰지 않는다."""
    local = faces[region[faces].any(1)]
    edges = np.unique(
        np.sort(local[:, [[0, 1], [1, 2], [2, 0]]].reshape(-1, 2), axis=1), axis=0
    )
    lengths = np.linalg.norm(points[edges[:, 0]] - points[edges[:, 1]], axis=1) * 1000
    graph = coo_matrix((lengths, edges.T), shape=(len(points), len(points))).tocsr()
    return graph, np.unique(edges)


def protected_distances(points, faces, views, region, ids, mirror, locked):
    graph, nodes = local_graph(points, faces, region)
    distances = []
    for slot in (FRONT, OBLIQUE):
        _, _, corners, _ = depth_contours.rasterize(points, faces, slot, views[slot])
        visible = np.zeros(len(points), bool)
        visible[corners.flatten()] = True
        locked[ids] |= visible[ids] | visible[mirror]
        sources = nodes[locked[nodes]]
        distances.append(
            dijkstra(graph, directed=False, indices=sources, min_only=True)
        )
    return distances


def prepare_shift(points, faces, views):
    """하나의 기준 메시와 카메라에서만 공유할 대칭 대응과 단위 변위를 계산한다."""
    x, y, z = points.T * 1000
    width, back = abs(x), -z
    region = (x < -65) & (y > 786) & (y < 852) & (back > 10) & (back < 62)
    ids = np.flatnonzero(region)
    distance, mirror = cKDTree(points).query(points[ids] * surface.REFLECTION)
    if not len(ids) or distance.max() > 1e-8 or len(np.unique(mirror)) != len(ids):
        raise ValueError("이륜 후연의 대칭 정점을 확인하세요.")
    center, radii = facial_detail.PATCHES[RIDGE]
    locked = ~region | (
        np.linalg.norm((np.stack([width, y, z], 1) - center) / radii, axis=1) < 1.12
    )
    front, oblique = protected_distances(
        points, faces, views, region, ids, mirror, locked
    )
    weight = (
        smooth((width - 69) / 12)
        * smooth((y - 789) / 24)
        * smooth((850 - y) / 12)
        * smooth((back - 13) / 12)
        * smooth((54 - back) / 14)
    )
    shift = (
        weight
        * (8 + 2 * smooth((829 - y) / 16))
        * smooth(front / 11)
        * smooth(oblique / 14)
    )
    shift[locked] = 0
    average = lobule_join.neighbor_average(faces, len(points), ids)
    for _ in range(10):
        shift[ids] = 0.5 * (shift[ids] + average @ shift)
        shift[locked] = 0
    return ids, mirror, shift[ids]


def shape_many(points, faces, views, strengths):
    """입력 순서대로 독립된 후보를 반환한다. 강도 검증이 끝난 후에만 계산을 시작한다."""
    values = tuple(strengths)
    if any(type(value) not in (int, float) or not 0 <= value <= 1 for value in values):
        raise ValueError("이륜 후연 강도는 0~1 범위입니다.")
    if any(values):
        ids, mirror, shift = prepare_shift(points, faces, views)
    for strength in values:
        result = points.copy()
        if strength:
            result[ids, 2] -= 0.001 * strength * shift
            result[mirror, 2] = result[ids, 2]
        yield result


def shape(points, faces, views, strength):
    return next(shape_many(points, faces, views, (strength,)))


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.126 검수본이 필요합니다.")
    camera = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength, camera
    )


def apply_generated(blob, strength, camera):
    if (
        hashlib.sha256(blob).hexdigest() != DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("이륜 후연 기준본과 카메라를 확인하세요.")
    model = geometry.parse_binary_model(blob, readonly=True)
    _, _, points, faces, _ = surface.read_part(model, 0)
    adjusted = shape(points, faces, json.loads(camera), strength)
    stats = lip_profile.deformation_report(points, adjusted, faces)
    report = {
        "stages": [{"reviewId": SOURCE, "sha256": DIGEST}],
        "deformation": stats,
        STRENGTH: strength,
    }
    return (
        replay_brow.build(blob, lambda _: adjusted) if stats["vertices"] else blob
    ), report
