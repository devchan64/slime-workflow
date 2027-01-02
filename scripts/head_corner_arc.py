"""내안각 아래 경계의 굴곡을 줄이고 끝점과 바깥 피부를 고정한다."""

from hashlib import sha256

import numpy as np

from scripts import head_lower_arc as arc

SOURCE_HASH = "06ee845e72afd7fcd43ec1b5c5caaea9629785db8928a002f19f4597022755f8"
COLUMNS = (101, 100, 99, 98, 97, 96, 27, 26, 25, 24, 23, 22, 21, 20, 19, 18)


def rim(p):
    return p[arc.LID_START : arc.LID_END].reshape(2, arc.ROWS, arc.WIDTH, 3)


def profile(p):
    return rim(p)[0, arc.BACK - 1, list(COLUMNS), :2] * 1000


def bending(p):
    path = profile(p)
    dx, dy = np.diff(path, axis=0).T
    if np.any(dx <= 0):
        raise ValueError("아래 눈꺼풀 가로 순서가 역전됐습니다.")
    turns = np.abs(np.diff(np.degrees(np.arctan2(dy, dx))))
    return {"maximumDegrees": float(turns.max()), "totalDegrees": float(turns.sum())}


def move(p, lift_mm):
    """내안각 끝과 5px 기준 부근, 바깥쪽 두 열을 고정하고 기울기 변화량의 제곱합을 줄인다."""
    x, y = profile(p).T
    slope = np.diff(np.eye(len(y)), axis=0) / np.diff(x)[:, None]
    diff = np.diff(slope, axis=0)
    free = np.array([i for i in range(1, len(y) - 2) if i != 5])
    shift = np.zeros_like(y)
    shift[free] = np.linalg.lstsq(diff[:, free], -diff @ y, rcond=None)[0]
    shift *= lift_mm / max(np.max(abs(shift)), 1e-12)
    q = p.copy()
    layers = rim(q)
    fade = np.interp(np.arange(arc.ROWS), [0, 6, 15, 23, 30], [0, 0.65, 1, 0.65, 0])
    layers[:, :, list(COLUMNS), 1] += fade[None, :, None] * shift[None, None, :] * 0.001
    return q


def build(data, lift_mm):
    if sha256(data).hexdigest() != SOURCE_HASH or not 0.001 <= lift_mm <= 0.4:
        raise ValueError("r27.263 원본과 내안각 경계 보정 폭을 확인하세요.")
    return arc.apply_lid_edit(data, lambda p: move(p, lift_mm))


def compare(before, after):
    values = []
    for blob in (before, after):
        model = arc.geometry.parse_binary_model(blob, readonly=True)
        values.append(bending(arc.surface.read_part(model, 0)[2]))
    return {"before": values[0], "after": values[1]}
