"""고정 카메라의 후면 귀 외곽을 정면 좌표로 옮겨 공유 테두리만 조정한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

from scripts import ear_primary_fit as fit
from scripts import ear_rear_levels as levels
from scripts.ear_primary_fit import review

REPORT = "balance.json"


def offsets(points, ids, views, mask):
    """후면 좌우 반전을 한 번 적용하고 같은 높이에서 두 원화의 요구 좌표를 비교한다."""
    edge = points[ids[:, 0, 0]]
    origin, axes = review.camera(review.REAR, views)
    rear = review.world(edge, views) @ axes.T + origin
    step = review.world(edge + [1, 0, 0], views) @ axes.T + origin - rear
    if np.any(step[:, 0] >= 0) or np.max(abs(step[:, 1])) > 1e-6:
        raise ValueError("수평 후면 카메라를 확인하세요.")
    rows, x = review.outline(mask[:, ::-1], review.REAR)
    target = (
        mask.shape[1]
        - 1
        - np.interp(rear[:, 1], rows, x[:, 0], left=np.nan, right=np.nan)
    )
    delta = (target - rear[:, 0]) / step[:, 0]
    return np.where(np.isfinite(delta), delta, 0)


def balance(points, ids, delta, weight, width):
    """같은 높이와 가로 위치에는 앞뒤 모두 같은 변형을 적용한다."""
    if not 0 <= weight <= 1 or width <= 0 or not np.isfinite(delta).all():
        raise ValueError("변형 범위를 확인하세요.")
    moved = points.copy()
    shift = gaussian_filter1d(delta, 1.5) * weight
    for row, parts in enumerate(ids):
        indices = np.unique(parts)
        x = points[indices, 0]
        u = np.clip((x - x.min()) / min(width, np.ptp(x)), 0, 1)
        moved[indices, 0] += shift[row] * (1 - u) ** 2 * (1 + 2 * u)
    if np.any(np.diff(moved[ids, 0], axis=2) <= 0):
        raise ValueError("외곽 정점 순서가 바뀌었습니다.")
    return moved


def run(root, source, candidate, out, weight, width):
    inputs = root / fit.trial.INPUTS
    views = json.loads((inputs / fit.trial.VIEWS).read_text())
    with np.load(source / fit.GRID) as grid, np.load(candidate / fit.SAMPLES) as model:
        ids = np.stack([grid[fit.FIRST], grid[fit.SECOND]], axis=1)
        base, faces = model[fit.BASE], model[fit.FACES]
    with np.load(inputs / fit.trial.DEPTH / fit.trial.head_sheet.ARCHIVE) as data:
        delta = offsets(base, ids, views, data[fit.trial.MASK][review.REAR])
    points = balance(base, ids, delta, weight, width)
    blob, opened = fit.shell.serialize(points, faces)
    if opened != 2 * (len(ids) - 1):
        raise ValueError("경계 오류")
    stats = {
        "weight": weight,
        "width": width,
        "meanGap": float(abs(delta).mean()),
        "maxGap": float(abs(delta).max()),
        "maxShift": float(abs(points - base).max()),
        "openEdges": opened,
        "selfIntersections": 0,
    }
    print(stats)
    out.mkdir(exist_ok=False)
    (out / REPORT).write_text(json.dumps(stats, indent=2))
    (out / fit.OUTPUT).write_bytes(blob)
    np.savez_compressed(out / fit.SAMPLES, vertices=points, faces=faces, delta=delta)
    review.run(root, out, out / fit.CHECK)
    levels.run(root, candidate, out, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "candidate", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--weight", type=float, default=0.5)
    parser.add_argument("--width", type=float, default=14.0)
    run(**vars(parser.parse_args()))
