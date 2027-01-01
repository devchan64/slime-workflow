"""원본에 고정한 좌우 대칭 부위의 후보 강도와 보호 범위를 검증한다."""

import numpy as np
from scipy.spatial import cKDTree

from . import region_tools

TEMPLATE = "regionTemplate"
STRENGTH = "strength"
INDICES = "indices"
POSITIONS = "positions"
EPSILON_M = 1e-7
REFLECTION = np.array([-1, 1, 1])


class RegionTrial:
    def __init__(self, points, *, sourceHash, bounds, edit, protected=()):
        self.points = points
        self.source_hash = sourceHash
        self.edit = edit
        box = np.asarray(bounds, dtype=float)
        if (
            box.shape != (2, 3)
            or not np.isfinite(box).all()
            or np.any(box[0] >= box[1])
            or box[0, 0] < 0
        ):
            raise ValueError("부위 범위를 |X|, Y, Z의 최소·최대 좌표로 지정하세요.")
        coords = points.copy()
        coords[:, 0] = abs(coords[:, 0])
        self.allowed = ((coords >= box[0]) & (coords <= box[1])).all(axis=1)
        if len(protected):
            self.allowed[region_tools.indices(protected, len(points))] = False
        distance, self.partner = cKDTree(points).query(points * REFLECTION)
        if distance.max() > EPSILON_M or not np.array_equal(
            self.partner[self.partner], np.arange(len(points))
        ):
            raise ValueError("원본 좌우 대응을 먼저 확인하세요.")
        self.allowed &= self.allowed[self.partner]
        handles = edit[region_tools.PAIRS]
        self.ids = region_tools.indices(handles[INDICES], len(points))
        if not self.allowed[self.ids].all():
            raise ValueError("부위 밖 또는 보호된 제어점입니다.")
        target = np.asarray(handles[POSITIONS], float)
        if target.shape != (len(self.ids), 3) or not np.isfinite(target).all():
            raise ValueError("목표 위치를 확인하세요.")
        self.offsets = target - points[self.ids]

    def expand(self, spec):
        if not isinstance(spec, dict) or set(spec) != {STRENGTH}:
            raise ValueError("템플릿 후보에는 강도만 지정하세요.")
        value = spec[STRENGTH]
        if type(value) not in (int, float) or not 0 <= value <= 2:
            raise ValueError("강도는 0~2 사이입니다.")
        targets = self.points[self.ids] + value * self.offsets
        return {
            **self.edit,
            region_tools.PAIRS: dict(
                indices=self.ids.tolist(), positions=targets.tolist()
            ),
        }

    def verify(self, result):
        if result.shape != self.points.shape or not np.isfinite(result).all():
            raise ValueError("변형 결과 좌표가 잘못되었습니다.")
        moved = np.linalg.norm(result - self.points, axis=1) > EPSILON_M
        if np.any(moved & ~self.allowed):
            raise ValueError("보호 영역까지 이동했습니다.")
        ids = np.flatnonzero(np.any(result != self.points, axis=1))
        error = np.linalg.norm(
            result[ids] * REFLECTION - result[self.partner[ids]], axis=1
        )
        if np.any(error > EPSILON_M):
            raise ValueError("좌우 대칭이 깨졌습니다.")
