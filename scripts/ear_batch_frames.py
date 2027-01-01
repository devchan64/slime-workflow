"""동일 위상 후보의 고정 면을 시점당 한 번만 렌더한다."""

import numpy as np
from workflow.domains.modeling_studio import depth_contours as dc, head_sheet


def layer(points, faces, indices, slot, view):
    """화면에 남은 표본만 반환한다. 같은 깊이의 순서를 비교할 때 원본 면 번호가 필요하다."""
    projected = dc.project(points, slot, view)
    numbers, weights = dc.visible_triangle_samples(projected, faces[indices])
    start = (len(numbers) - head_sheet.SIZE) // 2
    crop = slice(start, start + head_sheet.SIZE)
    pixels = np.nonzero(numbers[crop] >= 0)
    original = indices[numbers[crop][pixels]]
    corners = faces[original]
    bary = weights[crop][pixels]
    depths = (projected[corners, 2] * bary).sum(1)
    xyz = (points[corners] * bary[:, :, None]).sum(1) * 1000
    xyz[:, 0] = abs(xyz[:, 0])
    return pixels, original, depths, xyz


def frames(models, faces, slot, view):
    """후보 전체의 변경 정점을 먼저 찾고, 그 정점을 하나라도 쓰는 면은 후보마다 다시 그린다."""
    models = tuple(models)
    if not models or not len(faces):
        raise ValueError("같은 위상의 후보와 면이 필요합니다.")
    base = models[0]
    changed = np.zeros(len(base), bool)
    for points in models:
        if points.shape != base.shape or not np.isfinite(points).all():
            raise ValueError("후보 정점의 크기와 좌표를 확인하세요.")
        changed |= np.any(points != base, axis=1)
    moving = changed[faces].any(axis=1)
    static_ids = np.flatnonzero(~moving)
    dynamic_ids = np.flatnonzero(moving)
    shape = (head_sheet.SIZE, dc.FRAME_IMAGE_SHAPE[1])
    fixed_depth = np.full(shape, -np.inf)
    fixed_faces = np.full(shape, -1)
    fixed_xyz = np.full((*shape, 3), np.inf)
    if len(static_ids):
        pixels, numbers, depths, xyz = layer(base, faces, static_ids, slot, view)
        fixed_depth[pixels] = depths
        fixed_faces[pixels] = numbers
        fixed_xyz[pixels] = xyz
    for points in models:
        depth = fixed_depth.copy()
        coordinates = fixed_xyz.copy()
        if len(dynamic_ids):
            pixels, numbers, depths, xyz = layer(points, faces, dynamic_ids, slot, view)
            background = fixed_depth[pixels]
            # 원 렌더러와 동일하게 깊이가 같으면 나중에 그린 면이 남는다.
            keep = (depths > background) | (
                (depths == background) & (numbers > fixed_faces[pixels])
            )
            selected = tuple(axis[keep] for axis in pixels)
            depth[selected] = depths[keep]
            coordinates[selected] = xyz[keep]
        mask = np.isfinite(depth)
        depth[~mask] = 0
        yield depth.astype(np.float32), mask, coordinates
