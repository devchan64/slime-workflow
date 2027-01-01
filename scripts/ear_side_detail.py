"""정면 내부 정점을 움직여 측면의 굴곡을 조정하고 후면과 공유 외곽을 보호한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, minimum_filter

from scripts import ear_rear_refine as refine

fit = refine.fit
review = fit.review
STATS = "side-detail.json"


def deform(base, ids, delta, gain):
    front, rear = ids[:, 0], ids[:, 1]
    gap = np.array(
        [base[f, 2] - np.interp(base[f, 0], base[b, 0], base[b, 2]) for f, b in ids]
    )
    strength = np.clip((minimum_filter(gap, size=3) - 1) / 5, 0, 1)
    smooth = gaussian_filter(delta, 1.25) * strength
    # 측면 픽셀의 정면 가시 곡면에서만 이동한다. 후면 정점은 복사하지 않는다.
    result = base.copy()
    from scipy.optimize import isotonic_regression

    for line, step in zip(front, smooth, strict=True):
        x = base[line, 0]
        floor = x * 0.45
        residual = x - floor
        moved = np.clip(
            residual - gain * np.clip(step, -3, 3), residual[0], residual[-1]
        )
        moved[[0, -1]] = residual[[0, -1]]
        result[line, 0] = floor + isotonic_regression(moved).x
    result[rear] = base[rear]
    return result


def run(root, source, candidate, out, gain):
    inputs = root / fit.trial.INPUTS
    views = json.loads((inputs / fit.trial.VIEWS).read_text())
    with np.load(source / fit.GRID) as grid, np.load(candidate / fit.SAMPLES) as model:
        ids = np.stack([grid[fit.FIRST], grid[fit.SECOND]], axis=1)
        base, faces = model[fit.BASE], model[fit.FACES]
    slot = review.SIDE
    with np.load(inputs / fit.trial.DEPTH / fit.trial.head_sheet.ARCHIVE) as data:
        ref = data[fit.trial.DEPTH][slot].astype(float)
        mask = data[fit.trial.MASK][slot].astype(bool)
        fields = {
            s: (data[fit.trial.DEPTH][s], data[fit.trial.MASK][s])
            for s in (review.FRONT, review.REAR)
        }
    world = review.world(base, views)
    depth, valid = review.projected(world, faces, views, slot, ref.shape)
    common = valid & mask & np.isfinite(ref)
    inner = refine.levels.binary_erosion(common, iterations=3)
    origin, axes = review.camera(slot, views)
    screen = world[ids[:, 0]] @ axes.T + origin
    _, delta = refine.correction(ref, depth, common, inner, screen)
    points = deform(base, ids, delta, gain)
    corrected = fit.correct(points, faces, ids, views, fields, 0.9)
    corrected[ids[:, 1]] = base[ids[:, 1]]
    points = corrected
    blob, opened = fit.shell.serialize(points, faces)
    if opened != 2 * (len(ids) - 1):
        raise ValueError("경계 오류")
    stats = {
        "gain": gain,
        "maxShift": float(abs(points - base).max()),
        "openEdges": opened,
        "rearMotion": float(abs(points[ids[:, 1]] - base[ids[:, 1]]).max()),
    }
    print(stats)
    out.mkdir(exist_ok=False)
    (out / STATS).write_text(json.dumps(stats, indent=2))
    (out / fit.OUTPUT).write_bytes(blob)
    np.savez_compressed(out / fit.SAMPLES, vertices=points, faces=faces)
    review.run(root, out, out / fit.CHECK)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "candidate", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--gain", type=float, default=1.0)
    run(**vars(parser.parse_args()))
