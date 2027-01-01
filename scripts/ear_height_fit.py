"""고정된 정면·측면 폭 안에서 두 사선의 후방 극점 오차를 균형화한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

from scripts import ear_rim_arc as arc
from scripts.ear_volume_review import OUTLINES, camera, reconstruct, trial

METRICS = "limits.json"


def constraints(views, rows):
    """사선 좌표를 정면 x, 측면 z에 대한 일차식으로 환산한다."""
    world = reconstruct(np.vstack([np.zeros(3), np.eye(3)]), views)
    for slot, anchors in OUTLINES.items():
        origin, axes = camera(slot, views)
        probes = world @ axes.T + origin
        matrix = probes[1:] - probes[0]
        if np.max(abs(matrix[[0, 2], 1])) > 1e-6:
            raise ValueError("수평 카메라가 필요합니다.")
        y = probes[0, 1] + rows * matrix[1, 1]
        h, left, right = np.array(anchors).T
        yield (
            matrix[0, 0],
            matrix[2, 0],
            probes[0, 0] + rows * matrix[1, 0],
            np.interp(y, h, left),
            np.interp(y, h, right),
        )


def fit(points, ids, views):
    x = points[ids, 0]
    z = points[ids, 2]
    x0 = x.min((1, 2))
    x1 = x.max((1, 2))
    low = z.min((1, 2))
    high = z.max((1, 2))
    (a, b, c, l, r), (d, e, f, m, n) = constraints(views, points[ids[:, 0, 0], 1])
    if not (a > 0 > d and b > 0 and e > 0):
        raise ValueError("사선 방향 오류")
    # z 최솟값을 갖는 점 하나가 두 사선 왼쪽 경계를 동시에 넘어설 수 없는 정도.
    pivot = np.clip((l - c - b * low - m + f + e * low) / (a - d), x0, x1)
    deficit = np.maximum.reduce(
        [l - c - b * low - a * pivot, m - f - e * low - d * pivot, np.zeros_like(low)]
    )
    root_gap = np.maximum(0, r - (a * x1 + b * high + c))
    seam = (n - f - d * x0) / e
    ratio = gaussian_filter1d(np.clip((seam - low) / (high - low), 0.1, 0.94), 3)
    location = gaussian_filter1d(np.clip((pivot - x0) / (x1 - x0), 0.09, 0.75), 3)
    result = points.copy()
    for row, (front, rear) in enumerate(ids):
        if np.array_equal(front, rear):
            continue
        width = x1[row] - x0[row]
        span = high[row] - low[row]
        s = ratio[row] * min(1, row / 6, (len(ids) - 1 - row) / 6)
        u = (points[front, 0] - x0[row]) / width
        t = (points[rear, 0] - x0[row]) / width
        j = np.argmin(abs(t - location[row]))
        old = (points[front, 2] - low[row]) / span
        back = (points[rear, 2] - low[row]) / span
        # 공유선에서 전면 안쪽으로 부드럽게 감쇠한다.
        upper = old + s * (1 - old) * np.exp(-u * 5)
        lower = np.empty_like(back)
        lower[:j] = s * (1 - np.sqrt(np.clip(t[:j] / t[j], 0, 1))) ** 1.4
        v = (t[j:] - t[j]) / (1 - t[j])
        lower[j:] = np.interp(v, t, back)
        lower[j] = 0
        result[front, 2] = low[row] + span * upper
        result[rear, 2] = low[row] + span * lower
    return result, deficit, root_gap, location, ratio


def run(root, source, candidate, out):
    views = json.loads((root / trial.INPUTS / trial.VIEWS).read_text())
    with np.load(source / arc.GRID) as grid, np.load(candidate / arc.SAMPLES) as model:
        ids = np.stack([grid[arc.FIRST], grid[arc.SECOND]], axis=1)
        base, faces = model[arc.BASE], model[arc.FACES]
    result, limit, gap, location, ratio = fit(base, ids, views)
    for op in (np.min, np.max):
        np.testing.assert_allclose(
            op(base[ids, 2], axis=(1, 2)), op(result[ids, 2], axis=(1, 2)), atol=1e-6
        )
    blob, opened = arc.shell.serialize(result, faces)
    if opened != 2 * (len(ids) - 1):
        raise ValueError("경계 오류")
    out.mkdir(exist_ok=False)
    (out / arc.OUTPUT).write_bytes(blob)
    np.savez_compressed(
        out / arc.SAMPLES,
        vertices=result,
        faces=faces,
        location=location,
        ratio=ratio,
        limit=limit,
        gap=gap,
    )
    stats = {
        "centralRows": [10, len(ids) - 11],
        "minimaxMeanPx": float(limit[10:-10].mean()),
        "rootGapMeanPx": float(gap[10:-10].mean()),
        "openEdges": opened,
    }
    print(stats)
    (out / METRICS).write_text(json.dumps(stats, indent=2))
    arc.review.run(root, source, out, out / arc.REVIEW)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "candidate", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
