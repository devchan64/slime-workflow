"""절개본의 두피 단면과 이륜 가이드의 실제 가림을 직교 카메라에서 검사한다."""

import numpy as np

from scripts.ear_cross_section import section_lines
from scripts.ear_root_sections import MIRROR, pixels
from scripts.ear_view_limits import REAR_SLOT, SIDE_SLOT

SAMPLES = 48
EPS = 1e-6


def depth_at(lines, columns):
    """수평 단면의 선분이 픽셀 광선과 만나는 깊이 중 가장 가까운 값만 남긴다."""
    a, b = lines.transpose(1, 0, 2)
    delta = b - a
    visible = np.full(len(columns), -np.inf)
    for start, step in zip(a, delta, strict=True):
        if abs(step[0]) < EPS:
            hit = abs(columns - start[0]) < EPS
            visible[hit] = np.maximum(visible[hit], max(start[1], start[1] + step[1]))
            continue
        t = (columns - start[0]) / step[0]
        hit = (t >= 0) & (t <= 1)
        visible[hit] = np.maximum(visible[hit], start[1] + t[hit] * step[1])
    return visible


def crosses_scalp(curve, lines):
    """피부와 공유하는 시작점은 허용하고 나머지 구간의 횡단을 찾는다."""

    def cross(a, b):
        return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]

    a = curve[:-1, None, :]
    b = curve[1:, None, :]
    c, d = lines.transpose(1, 0, 2)
    det = cross(b - a, d - c)
    valid = abs(det) > EPS
    den = np.where(valid, det, 1)
    t = cross(c - a, d - c) / den
    u = cross(c - a, b - a) / den
    return bool(np.any(valid & (t > EPS) & (t <= 1) & (u >= 0) & (u <= 1)))


def arc(row, inset, rounding=1.0):
    """두 표식의 폭 상한보다 안쪽에 놓고 후연에서 접선을 수평으로 연결한다."""
    root, side, rear = np.array(
        [row[k] for k in ("rootMm", "sideLimitMm", "obliqueLimitMm")]
    )
    side[0] -= inset
    rear[0] -= inset
    if not root[0] < side[0] < rear[0]:
        raise ValueError("절개선과 후연의 폭 순서를 확인하세요.")
    t = np.linspace(0, 1, SAMPLES + 1)[:, None]
    rise = root + (side - root) * np.column_stack([t, t, 2 * t - t * t])
    forward = t * t / (rounding + (1 - rounding) * t)
    turn = side + (rear - side) * np.column_stack(
        [t + rounding * t * (1 - t), t, forward]
    )
    return np.vstack([rise, turn[1:]])


def probe(row, triangles, views, inset, rounding=1.0):
    guide = arc(row, inset, rounding)
    height = guide[0, 1]
    lines = section_lines(triangles, height)
    scalp = np.column_stack(
        [
            lines.reshape(-1, 2)[:, 0],
            np.full(lines.size // 2, height),
            -lines.reshape(-1, 2)[:, 1],
        ]
    )
    results = []
    for slot, index in ((SIDE_SLOT, SAMPLES), (REAR_SLOT, -1)):
        ref = np.array([row["sideLimitMm" if slot == SIDE_SLOT else "obliqueLimitMm"]])
        target = pixels(ref * MIRROR, slot, views[slot])[0, 0]
        projected = pixels(guide * MIRROR, slot, views[slot])[:, [0, 2]]
        layer = pixels(scalp * MIRROR, slot, views[slot])[:, [0, 2]].reshape(-1, 2, 2)
        column, depth = projected[index]
        occluder = depth_at(layer, np.array([column]))[0]
        results.append(
            {
                "slot": slot,
                "errorPx": float(column - target),
                "hiddenByScalp": bool(occluder > depth + EPS),
                "scalpMarginMm": float(depth - occluder)
                if np.isfinite(occluder)
                else None,
            }
        )
    return {
        "row": row["row"],
        "insetMm": inset,
        "rounding": rounding,
        "crossing": crosses_scalp(guide[:, [0, 2]] * [1, -1], lines),
        "marks": results,
    }


def sweep(rows, points, faces, views, masks):
    """가이드 전체가 양측 원화에 들어오는지 검사하며, 표식이 없는 행은 생성하지 않는다."""
    from scripts.ear_root_sections import support

    triangles = points[faces] * 1000
    low = triangles[:, :, 1].min(1)
    high = triangles[:, :, 1].max(1)
    records = []
    for row in rows:
        if row.get("rootMm") is None or row.get("obliqueLimitMm") is None:
            continue
        height = row["rootMm"][1]
        band = triangles[(low < height) & (high >= height)]
        for inset, rounding in (
            (0, 1),
            (0.5, 1),
            (1, 1),
            (2, 1),
            (0.5, 0.03),
            (0.8, 0.05),
            (0.9, 0.08),
        ):
            guide = arc(row, inset, rounding)
            item = probe(row, band, views, inset, rounding)
            supported = (support(guide, views, masks) == 8) & (
                support(guide * MIRROR, views, masks) == 8
            )
            item.update(outsideSamples=int((~supported).sum()), samples=len(guide))
            records.append(item)
    return records
