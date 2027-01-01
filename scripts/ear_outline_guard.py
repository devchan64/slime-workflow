"""원본 대비 허용 구간을 벗어난 단면의 경계 교점만 주변에 부드럽게 분배한다."""

import numpy as np

from scripts.map_ear_pairs import MARGIN, camera
from workflow.domains.modeling_studio import surface

PAD = 0.04
RADIUS = 3.0


def interval(row):
    a, b, original = row["x"]
    low = min(np.ceil(min(a, b) - MARGIN), original)
    high = max(np.floor(max(a, b) + MARGIN), original)
    return low - 1 + PAD, high - PAD


def constraints(q, edges, views, reports):
    result = []
    for report in reports:
        slot = report["slot"]
        if slot not in (0, 1, 2, 4):
            continue
        origin, axes = camera(slot, views)
        normal = axes[0] * surface.REFLECTION
        screen = (q * surface.REFLECTION) @ axes.T + origin
        a, b = screen[edges].transpose(1, 0, 2)
        for row in report["rows"]:
            if row["x"] is None or (slot != 2 and row["errorPx"] is None):
                continue
            y = row["y"]
            ids = np.flatnonzero((a[:, 1] > y) != (b[:, 1] > y))
            if not len(ids):
                continue
            t = (y - a[ids, 1]) / (b[ids, 1] - a[ids, 1])
            x = a[ids, 0] + t * (b[ids, 0] - a[ids, 0])
            j = np.argmax(x) if slot == 4 else np.argmin(x)
            lo, hi = interval(row)
            if slot == 2:
                # 좌우 원화가 불일치해도 기준본 측면의 후연 픽셀은 유지한다.
                original = row["x"][2]
                lo, hi = original - 1 + PAD, original - PAD
            if slot == 4:
                lo, hi = lo + 1, hi + 1
            change = np.clip(x[j], lo, hi) - x[j]
            if change == 0:
                continue
            u, v = q[edges[ids[j]]]
            result.append((u + t[j] * (v - u), normal, change))
    return result


def guard(p, q, f, ids, report):
    edges = surface.edge_table(f)[0]
    current = q * 1000
    for _ in range(5):
        fixes = constraints(current, edges, report["views"], report["reports"])
        if not fixes:
            break
        centers, normals, gaps = map(np.array, zip(*fixes, strict=True))
        if np.max(abs(gaps)) < 0.005:
            break

        def weights(points, centers=centers):
            return np.exp(
                -np.sum((points[:, None] - centers) ** 2, axis=2) / (2 * RADIUS**2)
            )

        kernel = weights(centers) * (normals @ normals.T)
        scale = np.linalg.solve(kernel + 0.25 * np.eye(len(fixes)), gaps)
        current[ids] += weights(current[ids]) @ (normals * scale[:, None])
    out = p.copy()
    out[ids] = current[ids] * 0.001
    return out
