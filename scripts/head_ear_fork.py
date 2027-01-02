"""r27.241 대이륜 갈래와 이개강 하단을 조형하고 측면 단면을 측정한다."""

from hashlib import sha256

import numpy as np

from scripts.head_helix_roll import diffuse, fit, helix

SOURCE_HASH = "f5da0f02e44676d03bf1f95c964a1459666bf577e5c23b88eac09fdc831197d7"


def relief(points, height_mm):
    if not 0 < height_mm <= 4:
        raise ValueError("갈래 높이는 0 초과 4 mm 이하로 지정하세요.")
    x, y, z = points.T * 1000
    smooth = fit.smooth
    span = (
        smooth((abs(x) - 66) / 5)
        * smooth((88 - abs(x)) / 5)
        * smooth((y - 794) / 6)
        * smooth((836 - y) / 6)
        * smooth((-z - 5) / 6)
        * smooth((z + 33) / 5)
    )
    branch = np.exp(-(((z + 25 - 0.28 * (y - 821)) / 2.8) ** 2) - ((y - 825) / 7) ** 4)
    hollow = np.exp(-(((y - 827) / 3.2) ** 2) - ((z + 18) / 4.5) ** 2)
    basin = np.exp(-(((y - 808) / 6) ** 2) - ((z + 23) / 5.8) ** 2)
    base = np.exp(-(((y - 800 + 0.3 * (z + 20)) / 3.3) ** 2) - ((z + 20) / 7) ** 4)
    result = points.copy()
    result[:, 0] += (
        np.sign(x)
        * height_mm
        * 0.001
        * span
        * (branch - 0.8 * hollow - 1.1 * basin + 0.65 * base)
    )
    return result, span


def build(data, height_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.241 전체 두상 원본을 확인하세요.")
    model, part, _ = helix.prepare(data, 0)
    points, faces = part[2:4]
    moved, span = relief(points, height_mm)
    result = diffuse(moved, faces, span, 0.16)
    fit.region_transfer.verify(points, result, faces, [])
    return helix.encode(model, part, result, 0)


def section(points, faces, y_mm, z_mm):
    """수평 절단선과 삼각형의 교점에서 +X 방향 최외곽을 구한다. 가려진 내부 면은 제외한다."""
    return sections(points, faces, [y_mm], z_mm)[0]


def sections(points, faces, heights_mm, z_mm):
    """공통 단면의 삼각형 높이 범위는 한 번만 구하고 교차하는 모서리만 보간한다."""
    triangles = (points * 1000)[faces]
    heights = triangles[:, :, 1]
    low, high = heights.min(1), heights.max(1)
    rows = []
    for y in heights_mm:
        selected = triangles[(low <= y) & (high > y)]
        end = np.roll(selected, 1, axis=1)
        crosses = (selected[:, :, 1] <= y) != (end[:, :, 1] <= y)
        a, b = selected[crosses], end[crosses]
        cut = a + (b - a) * ((y - a[:, 1]) / (b[:, 1] - a[:, 1]))[:, None]
        left, right = cut[::2], cut[1::2]
        valid = left[:, 2] != right[:, 2]
        left, right = left[valid], right[valid]
        delta = right - left
        fraction = (np.asarray(z_mm) - left[:, 2, None]) / delta[:, 2, None]
        hit = left[:, 0, None] + fraction * delta[:, 0, None]
        hits = np.max(
            hit, axis=0, initial=-np.inf, where=(fraction >= 0) & (fraction <= 1)
        )
        if not np.isfinite(hits).all():
            raise ValueError("단면에 표면 교점이 없는 구간이 있습니다.")
        rows.append(hits)
    return np.stack(rows)


def compare(before, after):
    """r27.241의 고정 단면에서 바닥과 이주의 상대 높이를 mm로 보고한다."""
    rows = []
    for data in (before, after):
        _, part, _ = helix.prepare(data, 0)
        points, faces = part[2:4]
        samples = []
        for height in (808, 810):
            floor, tragus = section(points, faces, height, np.array([-22.0, -14.0]))
            samples.append(
                {
                    "yMm": height,
                    "floorMm": float(floor),
                    "tragusMm": float(tragus),
                    "differenceMm": float(tragus - floor),
                }
            )
        rows.append(samples)
    return {"before": rows[0], "after": rows[1]}
