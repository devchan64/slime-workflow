"""후면 전체 깊이와 국소 굴곡을 함께 맞춘다. 공유 외곽과 정면 정점을 잠근다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates, minimum_filter
from scipy.spatial import cKDTree

from scripts import ear_primary_fit as fit
from scripts import ear_rear_levels as levels

review = fit.review
SUMMARY = "batch.json"
GAINS = (0.4, 0.6, 0.8)
DETAIL = (0.65, 1.0, 1.4)
ROOT = (0.0, 0.02)


def traces(field, common, inner):
    return [levels.levels(f, inner)[1] for f in (field, review.relief(field, common))]


def score(reference, actual):
    errors = []
    for a, b in zip(reference, actual, strict=True):
        x, y = np.argwhere(a), np.argwhere(b)
        if not len(x) or not len(y):
            return np.inf
        errors.append(
            (cKDTree(x).query(y)[0].mean() + cKDTree(y).query(x)[0].mean()) / 2
        )
    return float(np.mean(errors))


def correction(ref, depth, common, inner, screen):
    """원화 상대 깊이를 메시 깊이의 5~95 백분위에 맞춰 전체 및 국소 이동량을 구한다."""

    def residual(a, b):
        lo, hi = np.percentile(a[inner], [5, 95])
        start, end = np.percentile(b[inner], [5, 95])
        if hi <= lo or end <= start:
            raise ValueError("깊이 범위 부족")
        return (a - lo) * (end - start) / (hi - lo) + start - b

    def sample(field):
        weight = gaussian_filter(common.astype(float), 1.25)
        field = gaussian_filter(np.where(common, field, 0.0), 1.25) / np.maximum(
            weight, 1e-6
        )
        return map_coordinates(field, [screen[:, :, 1], screen[:, :, 0]], order=1)

    return sample(residual(ref, depth)), sample(
        residual(review.relief(ref, common), review.relief(depth, common))
    )


def deform(points, ids, delta, root):
    result = points.copy()
    rows, cols = np.indices(delta.shape)
    taper = np.clip(np.minimum(np.minimum(rows, len(ids) - 1 - rows), cols) / 4, 0, 1)
    gap = np.array(
        [
            np.interp(points[b, 0], points[a, 0], points[a, 2]) - points[b, 2]
            for a, b in ids
        ]
    )
    taper *= np.clip((minimum_filter(gap, size=5) - 2) / 4, 0, 1)
    taper *= np.clip(
        (points[ids[:, 1], 2] - points[ids[:, 1], 2].min(1, keepdims=True)) / 3, 0, 1
    )
    shift = np.clip(-gaussian_filter(delta, 1) * 1.55, -6, 6) * taper
    for i, (front, rear) in enumerate(ids):
        if np.array_equal(front, rear):
            continue
        z = points[rear, 2]
        upper = np.interp(points[rear, 0], points[front, 0], points[front, 2])
        pull = root * (upper - z) * np.linspace(0, 1, len(z)) ** 5 * taper[i]
        result[rear, 2] = np.clip(
            z + shift[i] + pull, z.min(), np.maximum(z, upper - 2)
        )
    return result


def run(root, source, candidate, out):
    inputs = root / fit.trial.INPUTS
    views = json.loads((inputs / fit.trial.VIEWS).read_text())
    with np.load(source / fit.GRID) as grid, np.load(candidate / fit.SAMPLES) as model:
        ids = np.stack([grid[fit.FIRST], grid[fit.SECOND]], axis=1)
        base, faces = model[fit.BASE], model[fit.FACES]
    slot = review.REAR
    with np.load(inputs / fit.trial.DEPTH / fit.trial.head_sheet.ARCHIVE) as data:
        ref = data[fit.trial.DEPTH][slot].astype(float)
        mask = data[fit.trial.MASK][slot].astype(bool)

    def render(points):
        return review.projected(
            review.world(points, views), faces, views, slot, ref.shape
        )

    depth, valid = render(base)
    common = valid & mask & np.isfinite(ref)
    inner = levels.binary_erosion(common, iterations=2)
    target = traces(ref, common, inner)

    def measure(field):
        return [
            score(a, b)
            for a, b in zip(target, traces(field, common, inner), strict=True)
        ]

    initial = measure(depth)

    def correlation(field):
        area = levels.binary_erosion(common, iterations=3)
        return float(
            np.corrcoef(*(review.relief(v, common)[area] for v in (ref, field)))[0, 1]
        )

    baseline_corr = correlation(depth)
    origin, axes = review.camera(slot, views)
    screen = review.world(base, views)[ids[:, 1]] @ axes.T + origin
    large, small = correction(ref, depth, common, inner, screen)
    trials = []
    options = []
    for gain in GAINS:
        for detail in DETAIL:
            for pull in ROOT:
                points = deform(base, ids, gain * large + detail * small, pull)
                actual, cover = render(points)
                if not cover[inner].all():
                    continue
                errors = measure(actual)
                if not np.isfinite(errors).all():
                    continue
                trials.append(
                    {"gain": gain, "detail": detail, "root": pull, "errors": errors}
                )
                trials[-1]["correlation"] = correlation(actual)
                if (
                    np.all(np.array(errors) < initial)
                    and trials[-1]["correlation"] >= baseline_corr
                ):
                    options.append((sum(errors), len(trials) - 1, points))
    for _, index, points in sorted(options):
        try:
            blob, opened = fit.shell.serialize(points, faces)
        except ValueError as exc:
            trials[index]["rejected"] = str(exc)
            continue
        if opened != 2 * (len(ids) - 1):
            raise ValueError("경계 오류")
        break
    else:
        raise ValueError("두 지표를 함께 개선한 유효 후보가 없습니다.")
    stats = {
        "initial": initial,
        "selected": index,
        "trials": trials,
        "openEdges": opened,
        "maxShift": float(abs(points - base).max()),
    }
    print(initial, trials[index])
    out.mkdir(exist_ok=False)
    (out / SUMMARY).write_text(json.dumps(stats, indent=2, allow_nan=False))
    (out / fit.OUTPUT).write_bytes(blob)
    np.savez_compressed(out / fit.SAMPLES, vertices=points, faces=faces)
    review.run(root, out, out / fit.CHECK)
    levels.run(root, candidate, out, out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "candidate", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
