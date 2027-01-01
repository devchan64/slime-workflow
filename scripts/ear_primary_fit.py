"""정면 좌표를 고정하고 실제 투영 높이에서 측면과 앞뒤 깊이를 국소 보정한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter, map_coordinates

from scripts import ear_primary_review as review
from scripts.ear_side_volume import (
    BASE,
    FACES,
    FIRST,
    GRID,
    OUTPUT,
    SAMPLES,
    SECOND,
    shell,
    trial,
)

CHECK = "primary"
STATS = "changes.json"


def profile(base, ids, views, limit):
    """같은 높이에 있는 측면 표본만 사용하고, 원화 밖은 목표 폭을 외삽하지 않는다."""
    origin, axes = review.camera(review.SIDE, views)
    y = (review.world(base[ids[:, 0, 0]], views) @ axes.T + origin)[:, 1]
    source = review.ANCHORS
    target = PchipInterpolator(source[:, 0], source[:, 1:], extrapolate=False)(y)
    z = base[ids, 2]
    lo = z.min((1, 2))
    hi = z.max((1, 2))
    diff = np.nan_to_num(target - np.stack([lo, hi], axis=1))
    shift = gaussian_filter(np.clip(diff, -limit, limit), (2, 0))
    fraction = (z - lo[:, None, None]) / (hi - lo)[:, None, None]
    result = base.copy()
    result[ids, 2] = (
        z
        + shift[:, 0, None, None] * (1 - fraction)
        + shift[:, 1, None, None] * fraction
    )
    return result


def correct(points, faces, ids, views, fields, gain, rear_only=False):
    result = points.copy()
    world = review.world(points, views)
    for slot, part, sign in [
        (review.FRONT, ids[:, 0], 1),
        (review.REAR, ids[:, 1], -1),
    ]:
        if rear_only and slot != review.REAR:
            continue
        ref, mask = fields[slot]
        actual, valid = review.projected(world, faces, views, slot, ref.shape)
        common = mask.astype(bool) & valid & np.isfinite(ref)
        a, b = [review.relief(f, common) for f in (ref, actual)]
        inner = review.binary_erosion(common, iterations=3)
        scale = np.std(b[inner]) / np.std(a[inner])
        residual = np.where(common, np.clip(a * scale - b, -2, 2), 0)
        origin, axes = review.camera(slot, views)
        screen = world[part] @ axes.T + origin
        sample = map_coordinates(residual, [screen[:, :, 1], screen[:, :, 0]], order=1)
        weight = np.sin(np.linspace(0, np.pi, len(part)))[:, None] * np.sin(
            np.linspace(0, np.pi, part.shape[1])
        )
        if rear_only:
            weight = np.minimum(1, weight * 3)
        result[part, 2] += sign * gain * gaussian_filter(sample, 1.5) * weight
    return result


def rear_shape(points, ids, views, fields, blend, cap):
    """후면 깊이장의 큰 흐름을 복원하고 정면과 측면의 외곽을 유지한다."""
    result = points.copy()
    ref, mask = fields[review.REAR]
    origin, axes = review.camera(review.REAR, views)
    rear = ids[:, 1]
    screen = review.world(points, views)[rear] @ axes.T + origin
    coords = [screen[:, :, 1], screen[:, :, 0]]
    support = map_coordinates(mask.astype(float), coords, order=1)
    raw = map_coordinates(np.where(mask, ref, 0.0).astype(float), coords, order=1)
    confidence = gaussian_filter(support, 1.6)
    values = gaussian_filter(raw, 1.6) / np.maximum(confidence, 1e-6)
    low, high = np.percentile(values[:, 4:-3], [5, 95])
    if not high > low:
        raise ValueError("후면 깊이값 부족")
    z_near, z_far = np.percentile(points[rear, 2], [5, 95])
    target = z_near + (z_far - z_near) * np.clip((high - values) / (high - low), 0, 1)
    for i, (front, back) in enumerate(ids):
        if np.array_equal(front, back):
            continue
        z = points[back, 2]
        ceiling = np.interp(points[back, 0], points[front, 0], points[front, 2])
        taper = np.clip(np.arange(len(back)) / 5, 0, 1) * min(
            1, i / 7, (len(ids) - 1 - i) / 7
        )
        goal = z + blend * taper * confidence[i] * np.clip(target[i] - z, -cap, cap)
        result[back, 2] = np.clip(goal, z.min(), np.maximum(z, ceiling - 3))
    return result


def run(root, source, candidate, out, limit, gain, steps, blend, cap):
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    with np.load(source / GRID) as grid, np.load(candidate / SAMPLES) as model:
        ids = np.stack([grid[FIRST], grid[SECOND]], axis=1)
        base, faces = model[BASE], model[FACES]
    with np.load(inputs / trial.DEPTH / trial.head_sheet.ARCHIVE) as data:
        fields = {
            s: (data[trial.DEPTH][s], data[trial.MASK][s])
            for s in (review.FRONT, review.REAR)
        }
    placed = profile(base, ids, views, limit)
    points = correct(placed, faces, ids, views, fields, gain)
    points = rear_shape(points, ids, views, fields, blend, cap)
    for _ in range(steps):
        points = correct(points, faces, ids, views, fields, 1.0, rear_only=True)
    blob, opened = shell.serialize(points, faces)
    if opened != 2 * (len(ids) - 1):
        raise ValueError("경계 오류")
    stats = {
        "cap": cap,
        "blend": blend,
        "rearSteps": steps,
        "limit": limit,
        "gain": gain,
        "maxMotion": float(abs(points - base).max()),
        "meanMotion": float(abs(points[:, 2] - base[:, 2]).mean()),
        "openEdges": opened,
        "selfIntersections": 0,
    }
    out.mkdir(exist_ok=False)
    (out / OUTPUT).write_bytes(blob)
    np.savez_compressed(out / SAMPLES, vertices=points, faces=faces)
    (out / STATS).write_text(json.dumps(stats, indent=2))
    print(stats)
    review.run(root, out, out / CHECK)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "candidate", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--limit", type=float, default=3.0)
    parser.add_argument("--gain", type=float, default=1.0)
    parser.add_argument("--steps", type=int, default=5)
    parser.add_argument("--blend", type=float, default=0.75)
    parser.add_argument("--cap", type=float, default=23)
    run(**vars(parser.parse_args()))
