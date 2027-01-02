"""얼굴 옆면과 이주 사이의 돌출을 실제 수평 단면에서 측정하고 줄인다."""

from functools import lru_cache
from hashlib import sha256

import numpy as np
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree
from threadpoolctl import threadpool_limits

from scripts.head_concha_base import MIRROR
from scripts.head_ear_fork import sections
from scripts.head_ear_posterior import guard_spacing
from scripts.head_helix_roll import fit, helix

SOURCE_HASH = "5508ad6dba671f4eec426468745acdb14e2d3bdbab744cf9ef407923e552557d"
HEIGHTS = np.arange(804, 819)
SAMPLES = np.arange(-14, 10.5, 0.5)


def profiles(points, faces):
    return sections(points, faces, HEIGHTS, SAMPLES)


def prominence(rows):
    # 앞쪽 Z 4~10 mm 구간의 중앙값을 같은 높이의 얼굴 기준으로 사용한다.
    return rows[:, SAMPLES <= -6].max(1) - np.median(rows[:, SAMPLES >= 4], axis=1)


def measure(data):
    _, part, _ = helix.prepare(data, 0)
    rows = profiles(*part[2:4])
    transition = rows[:, (SAMPLES >= -10) & (SAMPLES <= 4)]
    slope = np.abs(np.diff(transition, axis=1)) / 0.5
    return {
        "heightMm": HEIGHTS.tolist(),
        "peakAboveFaceMm": prominence(rows).tolist(),
        "slopeP95": float(np.percentile(slope, 95)),
    }


def relief(points, peaks, limit_mm):
    """같은 높이의 이개강 바닥도 함께 이동해 이주의 안쪽 경사를 보존한다."""
    if not 0 < limit_mm <= 5:
        raise ValueError("이주 후퇴 한도는 0 초과 5 mm 이하입니다.")
    x, y, z = points.T * 1000
    smooth = fit.smooth
    delta = np.clip(gaussian_filter1d(peaks, 1.0) - 1, 0, limit_mm)
    weight = (
        smooth((abs(x) - 58) / 7)
        * smooth((84 - abs(x)) / 8)
        * smooth((y - 800) / 9)
        * smooth((825 - y) / 9)
        * smooth((z + 29) / 10)
        * smooth((-3 - z) / 7)
    )
    moved = points.copy()
    moved[:, 0] -= 0.001 * np.sign(x) * np.interp(y, HEIGHTS, delta) * weight
    return moved


@lru_cache(maxsize=1)
def reflection_pairs(coordinates: bytes):
    """전체 원본의 정점 좌표가 같을 때만 좌우 대응을 공유한다."""
    points = np.frombuffer(coordinates, dtype=np.float64).reshape(-1, 3)
    pairs = cKDTree(points).query(points * MIRROR)[1]
    pairs.setflags(write=False)
    return pairs


def build(data, limit_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("이주 연결은 r27.251 전체 두상에서 시작합니다.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    target = relief(points, prominence(profiles(points, faces)), limit_mm)
    with threadpool_limits(limits=1, user_api="blas"):
        result = guard_spacing(points, target, faces)
    pair = reflection_pairs(np.asarray(points, dtype=np.float64).tobytes())
    result = (result + result[pair] * MIRROR) / 2
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)
