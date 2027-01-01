"""고정 카메라에서 국소 조형 후보끼리 변하지 않는 표면을 공유한다."""

import numpy as np

from . import appearance, depth_contours


def _layer(projected, faces, indices):
    """버퍼 간 동률을 원래 면 순서로 해결하기 위해 배정밀도 깊이를 보관한다."""
    ids, weights = appearance.visible_triangle_samples(projected, faces[indices])
    valid = ids >= 0
    ids[valid] = indices[ids[valid]]
    depths = np.full(ids.shape, -np.inf)
    depths[valid] = (projected[faces[ids[valid]], 2] * weights[valid]).sum(1)
    return ids, weights, depths


class LocalProjection:
    """같은 정점 순서와 토폴로지를 쓰는 한 시점 전용이다. 투영된 픽셀 XY와 깊이 Z를 받는다."""

    def __init__(self, vertices, faces, editable):
        self._vertices = np.array(vertices, dtype=float, copy=True)
        self._faces = np.array(faces, copy=True)
        self._editable = np.array(editable, copy=True)
        if (
            self._vertices.ndim != 2
            or self._vertices.shape[1] != 3
            or not np.isfinite(self._vertices).all()
        ):
            raise ValueError("유한한 3차원 기준 정점이 필요합니다.")
        if (
            self._editable.shape != (len(self._vertices),)
            or self._editable.dtype != bool
        ):
            raise ValueError("정점별 수정 허용 마스크를 지정하세요.")
        if (
            self._faces.ndim != 2
            or self._faces.shape[1] != 3
            or not np.issubdtype(self._faces.dtype, np.integer)
            or np.any((self._faces < 0) | (self._faces >= len(self._vertices)))
        ):
            raise ValueError("기준 정점 범위 안의 삼각형 인덱스가 필요합니다.")
        moving = self._editable[self._faces].any(1)
        if not moving.any() or moving.all():
            raise ValueError("고정된 면과 변형되는 면이 모두 필요합니다.")
        self._dynamic = np.flatnonzero(moving)
        self._static = _layer(self._vertices, self._faces, np.flatnonzero(~moving))

    def layers(self, vertices):
        """고정 영역 변경은 거부한다. 반환 배열은 다음 후보와 공유하지 않는다."""
        points = np.asarray(vertices, float)
        if points.shape != self._vertices.shape or not np.isfinite(points).all():
            raise ValueError("동일한 수의 유한한 후보 정점이 필요합니다.")
        if np.any((points != self._vertices).any(1) & ~self._editable):
            raise ValueError("고정 영역이 변경되어 깊이 버퍼를 다시 생성해야 합니다.")
        ids, weights, depths = _layer(points, self._faces, self._dynamic)
        fixed_ids, fixed_weights, fixed_depths = self._static
        fixed = (fixed_depths > depths) | ((fixed_depths == depths) & (fixed_ids > ids))
        ids[fixed] = fixed_ids[fixed]
        weights[fixed] = fixed_weights[fixed]
        depths[fixed] = fixed_depths[fixed]
        return ids, weights, depths

    def samples(self, projected):
        ids, weights, _ = self.layers(projected)
        return ids, weights


class LocalDepth(LocalProjection):
    """한 카메라의 월드 정점(m)을 받아 depth_contours.rasterize와 같은 형식으로 반환한다."""

    def __init__(self, vertices, faces, editable, index, view):
        self._index = index
        self._view = dict(view)
        super().__init__(
            depth_contours.project(np.asarray(vertices, float), index, self._view),
            faces,
            editable,
        )

    def rasterize(self, vertices):
        projected = depth_contours.project(
            np.asarray(vertices, float), self._index, self._view
        )
        ids, weights, depths = self.layers(projected)
        mask = ids >= 0
        depths[~mask] = 0
        return depths.astype(np.float32), mask, self._faces[ids[mask]], weights[mask]
