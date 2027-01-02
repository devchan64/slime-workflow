"""정면 아래 눈꺼풀의 중심 굴곡을 구면 위에서 정리한다."""

from hashlib import sha256

import numpy as np

from scripts import head_eye_balance as balance
from scripts.head_lid_seal import (
    BACK,
    LID_END,
    LID_START,
    ROWS,
    WIDTH,
    clearance,
    display_glb,
    fit,
    geometry,
    surface,
    update,
)

SOURCE_HASH = "a6d64c2a3db1301072695a31db8018ca340282c7534a5b253d60c30f74e7ae01"


def arc(points):
    rim = points[LID_START:LID_END].reshape(2, ROWS, WIDTH, 3)[0, BACK - 1] * 1000
    lower = rim[(rim[:, 1] < 823) & (rim[:, 0] > 23) & (rim[:, 0] < 48)]
    return lower[np.argsort(lower[:, 0])]


def bend(points):
    path = arc(points)
    angles = np.arctan2(*np.diff(path[:, :2], axis=0).T[::-1])
    return float(np.degrees(np.abs(np.diff(angles))).max())


def move(points, lift_mm):
    """같은 가로 위치의 피부와 안쪽 면을 안구 중심 주위에서 함께 회전한다."""
    path = arc(points)
    x, y, z = points.T * 1000
    h = np.abs(x)
    u, v = path[:, :2].T
    fitted = np.polynomial.Polynomial.fit(u, v, 3)
    s = fit.smooth
    fade = (
        s((h - 21) / 9)
        * s((50 - h) / 10)
        * s((826 - y) / 4)
        * s((y - 805) / 10)
        * s((z - 48) / 9)
    )
    shift = fitted(u) - v
    shift += (lift_mm - np.interp(37, u, shift)) * np.exp(-(((u - 37) / 8) ** 2))
    dy = y - 829.8
    dz = z - balance.SPACING_PIVOT[1]
    t = fade * np.interp(h, u, shift) / np.maximum(10, dz)
    q = points.copy()
    q[:, 1] += (dy * (np.cos(t) - 1) + dz * np.sin(t)) * 0.001
    q[:, 2] += (dz * (np.cos(t) - 1) - dy * np.sin(t)) * 0.001
    return q


def build(data, lift_mm):
    if sha256(data).hexdigest() != SOURCE_HASH or not -0.4 <= lift_mm <= 0.6:
        raise ValueError("r27.259와 중앙 이동량을 확인하세요.")
    return apply_lid_edit(data, lambda p: move(p, lift_mm))


def apply_lid_edit(data, transform):
    """보정된 피부와 원래의 폐안 종점을 함께 저장한 뒤 안구 간격을 확인한다."""
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    _, prim, p, f, _ = part
    q = transform(p)
    fit.region_transfer.verify(p, q, f, [])
    surface.write_part(model, part, q, f)
    for j, target in enumerate(prim[display_glb.TARGETS]):
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        posed = q + delta
        if j < 2:
            side = p[:, 0] > 0 if j == 0 else p[:, 0] < 0
            posed[side] = p[side] + delta[side]
        fit.region_transfer.verify(p + delta, posed, f, [])
        update(model, target, q, f, posed)
    blob = display_glb.compact_model(model)
    clearance(geometry.parse_binary_model(blob, readonly=True))
    return blob


def compare(before, after):
    """중립 자세에서 동일한 아래 눈꺼풀 구간의 최대 방향 변화량을 도 단위로 반환한다."""
    values = []
    for blob in (before, after):
        model = geometry.parse_binary_model(blob, readonly=True)
        values.append(bend(surface.read_part(model, 0)[2]))
    return {"beforeDegrees": values[0], "afterDegrees": values[1]}
