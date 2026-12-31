"""바인드 월드(m)에서 위치만 이식한다. 스냅샷은 호출자가 보관한다."""

import hashlib
import json

import numpy as np
from scipy.spatial import cKDTree

from .modeling import calculate_vertex_normals

SNAPSHOT = "regionSnapshot"
TRANSFER = "regionTransfer"
LOCKS = "regionLocks"
RESTORE = "restore"
PROJECT = "project"
SURFACE_PROJECT = "surfaceProject"
TRIANGLES = "triangles"
CONFIDENCE = "transferConfidence"
PARAMETRIC = "parametric"
CHART = "regionChart"
DIGEST = "snapshotHash"
MAX_POINTS = 20000
MAX_MOVE = 0.05
MAX_PROJECT = 0.003
MIN_ALIGNMENT = 0.75


def digest(record):
    return hashlib.sha256(
        json.dumps(record, sort_keys=True, allow_nan=False).encode()
    ).hexdigest()


def topology_key(points, faces):
    return hashlib.sha256(
        np.asarray([len(points)], "<i8").tobytes() + np.asarray(faces, "<i8").tobytes()
    ).hexdigest()


def bounds(points, box):
    limits = np.asarray(box, float)
    if (
        limits.shape != (2, 3)
        or not np.isfinite(limits).all()
        or np.any(limits[0] >= limits[1])
    ):
        raise ValueError("영역의 최소·최대 좌표를 확인하세요.")
    return np.minimum(points - limits[0], limits[1] - points).min(axis=1)


def snapshot(points, faces, box):
    ids = np.flatnonzero(bounds(points, box) >= 0)
    if not 0 < len(ids) <= MAX_POINTS:
        raise ValueError("스냅샷 영역은 1~20000개 정점을 포함해야 합니다.")
    normals = calculate_vertex_normals(points, faces)
    record = dict(
        box=box,
        topology=topology_key(points, faces),
        indices=ids.tolist(),
        positions=points[ids].tolist(),
        normals=normals[ids].tolist(),
    )
    lookup = np.full(len(points), -1, dtype=int)
    lookup[ids] = np.arange(len(ids))
    local = lookup[faces]
    record[TRIANGLES] = local[(local >= 0).all(axis=1)].tolist()
    return {**record, DIGEST: digest(record)}


def project(points, faces, record, source):
    """다른 연결 구조에서는 근접한 같은 방향 표면의 법선 변위만 경계에서 감쇠한다."""
    depth = bounds(points, record["box"])
    ids = np.flatnonzero(depth > 0)
    normals = calculate_vertex_normals(points, faces)[ids]
    distance, nearest = cKDTree(source).query(points[ids])
    donor = np.asarray(record["normals"], float)
    if donor.shape != source.shape or not np.isfinite(donor).all():
        raise ValueError("원본 법선을 확인하세요.")
    aligned = np.sum(normals * donor[nearest], axis=1) >= MIN_ALIGNMENT
    valid = (distance <= MAX_PROJECT) & aligned
    if not valid.any():
        raise ValueError("거리와 법선 조건에 맞는 대응점이 없습니다.")
    offset = np.sum((source[nearest] - points[ids]) * normals, axis=1)
    weight = np.clip(depth[ids] / MAX_PROJECT, 0, 1)
    return ids[valid], (normals * (offset * weight)[:, None])[valid], int(sum(~valid))


def transfer(points, faces, edit):
    record = dict(edit[SNAPSHOT])
    expected = record.pop(DIGEST, None)
    if expected != digest(record):
        raise ValueError("스냅샷 해시가 다릅니다.")
    source = np.asarray(record["positions"], float)
    strength = float(edit.get("strength", 1))
    if (
        not 0 < strength <= 1
        or source.shape != (len(record["indices"]), 3)
        or not 0 < len(source) <= MAX_POINTS
        or not np.isfinite(source).all()
        or np.any(bounds(source, record["box"]) < 0)
    ):
        raise ValueError("스냅샷 좌표 또는 강도를 확인하세요.")
    mode = edit.get("mode", RESTORE)
    diagnostics = {}
    if mode == RESTORE:
        ids = np.asarray(record["indices"])
        if (
            record["topology"] != topology_key(points, faces)
            or ids.ndim != 1
            or ids.dtype.kind != "i"
            or ids[0] < 0
            or ids[-1] >= len(points)
            or np.any(np.diff(ids) <= 0)
        ):
            raise ValueError("정점과 면 연결이 달라 직접 복원할 수 없습니다.")
        delta = source - points[ids]
        skipped = 0
    elif mode == SURFACE_PROJECT:
        ids, delta, skipped, diagnostics[CONFIDENCE] = surface_project(
            points, faces, record, source
        )
    elif mode == PARAMETRIC:
        ids, delta, skipped = parametric(points, faces, record, source, edit[CHART])
    elif mode == PROJECT:
        ids, delta, skipped = project(points, faces, record, source)
    else:
        raise ValueError("영역 이식 방식을 확인하세요.")
    if np.any(np.linalg.norm(delta, axis=1) > MAX_MOVE):
        raise ValueError("영역 변위가 50mm를 초과합니다.")
    result = points.copy()
    result[ids] += strength * delta
    return result, dict(
        matched=len(ids), skipped=skipped, snapshotHash=expected, **diagnostics
    )


def verify(points, edited, faces, locks):
    """위치 보존과 국소 면 뒤집힘을 확인한다. 충돌 검사는 기존 preview가 맡는다."""
    moved = np.any(points != edited, axis=1)
    for box in locks:
        if np.any(moved & (bounds(points, box) >= 0)):
            raise ValueError("잠긴 영역의 정점이 이동했습니다.")
    affected = faces[moved[faces].any(axis=1)]

    def vectors(vertices):
        tri = vertices[affected]
        return np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])

    if np.any(np.sum(vectors(points) * vectors(edited), axis=1) <= 0):
        raise ValueError("이식 후 면 방향이 뒤집히거나 퇴화했습니다. 강도를 낮추세요.")


def parametric(points, faces, record, source, chart):
    """생성 시 보관한 원본 정점 격자와 대상별 (행, 열)을 쓴다. 누락 시 외삽하지 않는다."""
    from scipy.ndimage import map_coordinates

    if chart["sourceTopology"] != record["topology"] or chart[
        "targetTopology"
    ] != topology_key(points, faces):
        raise ValueError("생성 좌표의 원본 또는 대상 토폴로지가 다릅니다.")
    grid = np.asarray(chart["grid"])
    ids = np.asarray(chart["targets"])
    rc = np.asarray(chart["samples"], float)
    if (
        grid.ndim != 2
        or grid.dtype.kind != "i"
        or min(grid.shape) < 2
        or grid.size > MAX_POINTS
        or ids.ndim != 1
        or ids.dtype.kind != "i"
        or not 0 < len(ids) <= MAX_POINTS
        or ids.min() < 0
        or ids.max() >= len(points)
        or len(np.unique(ids)) != len(ids)
        or rc.shape != (len(ids), 2)
        or not np.isfinite(rc).all()
        or np.any(rc < 0)
        or np.any(rc > np.array(grid.shape) - 1)
    ):
        raise ValueError("정점 격자와 대상별 생성 좌표를 확인하세요.")
    original = np.asarray(record["indices"])
    if (
        original.ndim != 1
        or original.dtype.kind != "i"
        or np.any(np.diff(original) <= 0)
    ):
        raise ValueError("원본 정점 번호가 올바르지 않습니다.")
    local = np.searchsorted(original, grid)
    if local.max() >= len(source) or not np.array_equal(original[local], grid):
        raise ValueError("스냅샷에 격자 정점이 누락되었습니다.")
    sampled = np.column_stack(
        [map_coordinates(axis[local], rc.T, order=1) for axis in source.T]
    )
    depth = bounds(points[ids], chart["box"])
    weight = np.clip(depth / MAX_PROJECT, 0, 1)
    valid = weight > 0
    if not valid.any():
        raise ValueError("이식 범위에 대상이 없습니다.")
    return (
        ids[valid],
        ((sampled - points[ids]) * weight[:, None])[valid],
        int(sum(~valid)),
    )


def surface_project(points, faces, record, source):
    """양방향 법선과 원본 삼각형 교차를 구한다. 서로 다른 층이 겹치는 대응은 버린다."""
    triangles = np.asarray(record.get(TRIANGLES))
    if (
        triangles.ndim != 2
        or triangles.shape[1] != 3
        or not len(triangles)
        or triangles.dtype.kind != "i"
        or triangles.min() < 0
        or triangles.max() >= len(source)
    ):
        raise ValueError("삼각형을 포함한 스냅샷을 다시 만드세요.")
    tri = source[triangles]
    centers = tri.mean(axis=1)
    radius = np.linalg.norm(tri - centers[:, None], axis=2).max() + MAX_PROJECT
    tree = cKDTree(centers)
    depth = bounds(points, record["box"])
    ids = np.flatnonzero(depth > 0)
    if not 0 < len(ids) <= MAX_POINTS:
        raise ValueError("삼각형 투영 영역을 확인하세요.")
    normals = calculate_vertex_normals(points, faces)
    accepted = []
    offsets = []
    confidence = []
    ambiguous = 0
    for vertex in ids:
        origin = points[vertex]
        ray = normals[vertex]
        nearby = tree.query_ball_point(origin, radius)
        if not nearby:
            continue
        a, b, c = tri[nearby].transpose(1, 0, 2)
        normal = np.cross(b - a, c - a)
        area = np.linalg.norm(normal, axis=1)
        denominator = normal @ ray
        valid = (area > 0) & (np.abs(denominator) > 1e-10 * area)
        distance = np.divide(
            ((a - origin) * normal).sum(1),
            denominator,
            out=np.zeros_like(area),
            where=valid,
        )
        hit = origin + distance[:, None] * ray
        valid &= abs(distance) <= MAX_PROJECT
        for start, end in ((a, b), (b, c), (c, a)):
            valid &= (np.cross(end - start, hit - start) * normal).sum(
                1
            ) >= -1e-9 * area**2
        if not valid.any():
            continue
        if np.ptp(distance[valid]) > 1e-7:
            ambiguous += 1
            continue
        aligned = valid & (denominator >= MIN_ALIGNMENT * area)
        if not aligned.any():
            continue
        k = np.flatnonzero(aligned)[0]
        accepted.append(vertex)
        offsets.append(ray * distance[k] * min(1, depth[vertex] / MAX_PROJECT))
        confidence.append(
            float((1 - abs(distance[k]) / MAX_PROJECT) * denominator[k] / area[k])
        )
    if not accepted:
        raise ValueError("단일 교차면을 확인하지 못했습니다.")
    return (
        np.array(accepted),
        np.array(offsets),
        len(ids) - len(accepted),
        dict(
            indices=[int(i) for i in accepted], scores=confidence, ambiguous=ambiguous
        ),
    )
