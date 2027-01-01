"""r27.136의 기존 절개 정점을 움직이지 않고 후연 구간만 시험 연결한다."""

import numpy as np
from scipy.interpolate import PchipInterpolator

from scripts.ear_root_sections import MIRROR, support
from scripts.ear_section_probe import arc
from workflow.domains.modeling_studio import surface, topology

BACK_LIMIT_MM = -28
SPLIT = 24


def loft(points, faces, rows, inset, rounding):
    guides = [row for row in rows if row.get("obliqueLimitMm") and row.get("rootMm")]
    guides.sort(key=lambda row: row["rootMm"][1])
    heights = np.array([row["rootMm"][1] for row in guides])
    if len(heights) < 2 or np.any(np.diff(heights) <= 0):
        raise ValueError("서로 다른 높이의 유효 단면이 필요합니다.")
    mm = points * 1000
    edges, counts, _ = surface.edge_table(faces)
    boundary = edges[counts == 1]
    keep = (
        (mm[:, 0] > 0)
        & (mm[:, 2] < BACK_LIMIT_MM)
        & (mm[:, 1] >= heights[0])
        & (mm[:, 1] <= heights[-1])
    )
    chain = boundary[keep[boundary].all(1)]
    ids = np.unique(chain)
    ids = ids[np.argsort(mm[ids, 1])]
    if len(ids) < 2 or set(map(tuple, np.sort(chain, axis=1))) != set(
        map(tuple, np.sort(np.column_stack([ids[:-1], ids[1:]]), axis=1))
    ):
        raise ValueError("절개선 후연이 연속적이지 않습니다.")
    roots = mm[ids]
    curves = np.stack([arc(row, inset, rounding) for row in guides])
    grid = PchipInterpolator(heights, curves, axis=0)(roots[:, 1])
    correction = roots - grid[:, 0]
    blend = np.maximum(0, 1 - np.arange(grid.shape[1]) / SPLIT) ** 2
    grid += correction[:, None, :] * blend[None, :, None]
    grid[:, 0] = roots
    grid[:, :, 1] = roots[:, 1, None]
    return ids, grid


def connect(points, faces, ids, grid):
    """공유 절개선의 원래 면과 반대 방향으로 새 경계의 감김을 맞춘다."""
    count = len(points)
    layout = np.column_stack(
        [ids, np.arange(grid[:, 1:].size // 3).reshape(len(ids), -1) + count]
    )
    a, b, c, d = (
        x.ravel()
        for x in (layout[:-1, :-1], layout[1:, :-1], layout[1:, 1:], layout[:-1, 1:])
    )
    triangles = np.vstack([np.column_stack([a, b, c]), np.column_stack([a, c, d])])
    if np.any((faces == ids[0]) & (np.roll(faces, -1, axis=1) == ids[1])):
        triangles = triangles[:, ::-1]
    return np.vstack([points, grid[:, 1:].reshape(-1, 3) / 1000]), triangles


def inspect(points, faces, ids, grid, views, masks):
    all_points, patch = connect(points, faces, ids, grid)
    low = grid.min((0, 1)) / 1000 - 1e-8
    high = grid.max((0, 1)) / 1000 + 1e-8
    source = points[faces]
    near = ((source.max(1) >= low) & (source.min(1) <= high)).all(1)
    merged = np.vstack([faces[near], patch])
    vertices, local = np.unique(merged, return_inverse=True)
    report = topology.self_intersections(all_points[vertices], local.reshape(-1, 3))
    _, counts, wrong = surface.edge_table(merged)
    samples = np.vstack([grid.reshape(-1, 3), all_points[patch].mean(1) * 1000])
    valid = (support(samples, views, masks) == 8) & (
        support(samples * MIRROR, views, masks) == 8
    )
    return {
        "crossings": report["count"],
        "windingErrors": wrong,
        "nonManifold": int((counts > 2).sum()),
        "outside": int((~valid).sum()),
        "samples": len(samples),
        "shared": len(ids),
        "faces": len(patch),
    }


def align_oblique(grid, views, inset, reference_inset=0.5):
    """뒤사선 표식의 화면 열을 유지하도록 외측 폭 조정량을 전후 거리로 변환한다."""
    from scripts.ear_section_probe import SAMPLES
    from scripts.ear_view_limits import REAR_SLOT, projection_matrix

    _, matrix = projection_matrix(REAR_SLOT, views[REAR_SLOT])
    if abs(matrix[0, 2]) < 1e-8:
        raise ValueError("뒤사선 투영이 필요합니다.")
    delta = -(inset - reference_inset) * matrix[0, 0] / matrix[0, 2]
    result = grid.copy()
    result[:, SAMPLES:, 2] += delta * np.linspace(0, 1, SAMPLES + 1) ** 2
    return result


def coverage(grid, views, masks):
    """양측 시험 곡면의 투영 픽셀을 원화 마스크와 대조한다. 가림은 포함하지 않는다."""
    from scripts.ear_root_sections import OFFSET
    from workflow.domains.modeling_studio import depth_contours as dc

    n, m = grid.shape[:2]
    layout = np.arange(n * m).reshape(n, m)
    a, b, c, d = (
        x.ravel()
        for x in (layout[:-1, :-1], layout[1:, :-1], layout[1:, 1:], layout[:-1, 1:])
    )
    patch = np.vstack([np.column_stack([a, b, c]), np.column_stack([a, c, d])])
    points = grid.reshape(-1, 3) / 1000
    pair = np.vstack([points, points * MIRROR])
    faces = np.vstack([patch, patch[:, ::-1] + len(points)])
    for slot, view in enumerate(views):
        mask = dc.rasterize(pair, faces, slot, view)[1]
        yield mask[OFFSET : OFFSET + len(masks[slot])]


def evaluate(points, faces, rows, views, masks):
    """같은 경계에서 기준 곡면과 보정 곡면의 표본 및 투영 검사를 반복한다."""
    reports = []
    grids = []
    for inset in (0.5, 1.3):
        ids, grid = loft(points, faces, rows, inset, 0.03)
        grid = align_oblique(grid, views, inset)
        report = inspect(points, faces, ids, grid, views, masks)
        covered = np.stack(list(coverage(grid, views, masks)))
        report.update(
            inset=inset,
            outsidePx=(covered & ~masks.astype(bool)).sum((1, 2)).tolist(),
            pixels=covered.sum((1, 2)).tolist(),
        )
        reports.append(report)
        grids.append(grid)
    return reports, np.stack(grids), ids
