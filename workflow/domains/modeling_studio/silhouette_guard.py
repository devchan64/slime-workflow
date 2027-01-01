"""대칭 국소 조형에서 기준 메시의 8방향 가시 외곽을 보호한다."""

import numpy as np
from scipy.ndimage import distance_transform_edt, map_coordinates
from scipy.spatial import cKDTree

from . import depth_contours, head_review, lobule_join
from .replay_aperture import smooth


def protect(points, adjusted, faces, views, *, margin_px=1, fade_px=8):
    """가장 가까운 투영 경계까지의 거리를 사용한다. 반대편은 같은 강도로 제한한다."""
    if len(views) != head_review.VIEW_COUNT or not 0 <= margin_px or not fade_px > 0:
        raise ValueError("외곽 보호 카메라와 픽셀 폭을 확인하세요.")
    ids = np.flatnonzero(np.any(points != adjusted, axis=1))
    if not len(ids):
        return points.copy()
    gap, mirror = cKDTree(points).query(points[ids] * lobule_join.MIRROR)
    if gap.max() > 1e-8 or not np.array_equal(np.sort(mirror), ids):
        raise ValueError("외곽 보호 영역에 대응하는 좌우 정점이 필요합니다.")
    distances = np.full(len(points), np.inf)
    for slot, view in enumerate(views):
        mask = depth_contours.rasterize(points, faces, slot, view)[1]
        pixels = depth_contours.project(points[ids], slot, view)
        sample = map_coordinates(
            distance_transform_edt(mask), pixels[:, 1::-1].T, order=1
        )
        distances[ids] = np.minimum(distances[ids], sample)
    nearest = np.minimum(distances[ids], distances[mirror])
    result = points.copy()
    result[ids] += smooth((nearest - margin_px) / fade_px)[:, None] * (
        adjusted[ids] - points[ids]
    )
    return result
