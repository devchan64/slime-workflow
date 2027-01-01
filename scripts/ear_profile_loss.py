"""측면 윤곽 최적화용 위치·함몰 비용과 분석적 기울기."""

import numpy as np

from scripts.review_ear_landmarks import HALF_SPANS, SIDE_POSTERIOR


class ProfileLoss:
    """정면 보호 후 측면의 연속한 행에서만 사용한다. 가려진 점을 0으로 대체하지 않는다."""

    def __init__(self, landmarks=SIDE_POSTERIOR, half_spans=HALF_SPANS):
        heights, positions = np.asarray(landmarks, float).T
        if not np.isfinite([heights, positions]).all() or np.any(np.diff(heights) <= 0):
            raise ValueError("기준점을 높이순으로 지정하세요.")
        self.rows = np.arange(heights[0], heights[-1] + 1)
        self.target = np.interp(self.rows, heights, positions)
        eye = np.eye(len(self.rows))
        if not half_spans or any(
            type(s) is not int or s < 1 or 2 * s >= len(eye) for s in half_spans
        ):
            raise ValueError("함몰 검사 폭을 확인하세요.")
        self.chords = np.vstack(
            [eye[s:-s] - 0.5 * (eye[: -2 * s] + eye[2 * s :]) for s in half_spans]
        )

    def evaluate(self, positions, *, inset_weight=5.0, allowance_px=0.15):
        """후연의 행별 화면 X에 대한 기울기를 반환한다. 최종 판정은 실제 투영 결과로 한다."""
        positions = np.asarray(positions, float)
        if positions.shape != self.target.shape or not np.isfinite(positions).all():
            raise ValueError("연속한 후연의 모든 행이 필요합니다.")
        if (
            not np.isfinite([inset_weight, allowance_px]).all()
            or min(inset_weight, allowance_px) < 0
        ):
            raise ValueError("함몰 가중치와 허용량을 확인하세요.")
        deviation = positions - self.target
        inset = np.maximum(0, self.chords @ positions - allowance_px)
        cost = 0.04 * np.mean(deviation**2) + inset_weight * np.mean(inset**2)
        gradient = 0.08 * deviation / len(deviation) + 2 * inset_weight * (
            self.chords.T @ inset
        ) / len(inset)
        return float(cost), gradient


class SectionEnvelope:
    """고정 높이에서 모서리 교점을 재사용한다. 화면 Y 또는 위상이 바뀌면 다시 만든다."""

    def __init__(self, pixels, edges, rows, *, softness_px=0.5):
        from scipy.sparse import csr_matrix

        pixels = np.asarray(pixels, float)
        edges = np.asarray(edges)
        rows = np.asarray(rows, float)
        if (
            pixels.ndim != 2
            or pixels.shape[1] != 2
            or not np.isfinite(pixels).all()
            or edges.ndim != 2
            or edges.shape[1] != 2
            or edges.dtype.kind not in "iu"
            or (edges < 0).any()
            or (edges >= len(pixels)).any()
            or rows.ndim != 1
            or not len(rows)
            or not np.isfinite(rows).all()
            or (np.diff(rows) <= 0).any()
            or not np.isfinite(softness_px)
            or softness_px <= 0
        ):
            raise ValueError("투영점·모서리·오름차순 단면 높이와 완화 폭을 확인하세요.")
        self.softness = softness_px
        self.count = len(rows)
        y = pixels[:, 1]
        first, last = edges.T
        # 위 끝만 포함해 한 꼭짓점을 지나는 연속 모서리를 중복 집계하지 않는다.
        start = np.searchsorted(rows, np.minimum(y[first], y[last]))
        stop = np.searchsorted(rows, np.maximum(y[first], y[last]))
        repeat = stop - start
        owner = np.repeat(np.arange(len(edges)), repeat)
        self.line = np.arange(len(owner)) + np.repeat(
            start - (np.cumsum(repeat) - repeat), repeat
        )
        if len(np.unique(self.line)) != self.count:
            raise ValueError("교점이 없는 단면은 추정하지 않습니다.")
        i, j = first[owner], last[owner]
        t = (rows[self.line] - y[i]) / (y[j] - y[i])
        self.matrix = csr_matrix(
            (np.r_[1 - t, t], (np.tile(np.arange(len(owner)), 2), np.r_[i, j])),
            shape=(len(owner), len(pixels)),
        )
        self.origin = self.matrix @ pixels[:, 0]
        self.baseline = self._soft_min(self.origin)[0]

    def _soft_min(self, x):
        minimum = np.full(self.count, np.inf)
        np.minimum.at(minimum, self.line, x)
        weight = np.exp((minimum[self.line] - x) / self.softness)
        total = np.bincount(self.line, weight)
        return minimum - self.softness * np.log(total), weight / total[self.line]

    def displacement(self, dx):
        """단면별 후연 이동량과 정점 X에 대한 희소 미분을 반환한다. 가림은 실제 렌더로 검증한다."""
        from scipy.sparse import csr_matrix

        dx = np.asarray(dx, float)
        if dx.shape != (self.matrix.shape[1],) or not np.isfinite(dx).all():
            raise ValueError("모든 투영점의 수평 변위를 확인하세요.")
        positions, weights = self._soft_min(self.origin + self.matrix @ dx)
        combine = csr_matrix(
            (weights, (self.line, np.arange(len(weights)))),
            shape=(self.count, len(weights)),
        )
        return positions - self.baseline, combine @ self.matrix
