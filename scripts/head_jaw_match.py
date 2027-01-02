"""정면 적층 두상의 정합 측면 하악선을 추적하고 정면 손실이 감소하는 폭 보정을 찾는다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

from scripts import head_ear_depth_cache as cache
from scripts import head_jaw_fair as jaw
from scripts import head_jaw_ridge as ridge

ear = cache.ear
trial = cache.trial
COLUMNS = (199, 268)
MEASURED = 38
REPORT = "jaw-match.json"
REFERENCE = "depth2"
MASK = "mask2"
VISIBLE = "visible2"


def trace(depth, visible):
    return ridge.trace_ridge(depth, visible, COLUMNS, (278, 335), sigma=3, margin=6)


def adjust(points, camera, target, gain, offset):
    """정합한 측면의 높이를 따라 폭만 조절한다. 뒤쪽 목과 턱끝을 제외한다."""
    origin, basis = camera
    u, w = origin[:2, None] + basis[:2, 1:] @ points[:, 1:].T * 1000
    width = abs(points[:, 0]) * 1000
    center = np.interp(
        u, np.arange(*COLUMNS), gaussian_filter1d(target.astype(float), 3)
    )
    s = ear.fresh.head.smooth
    window = (
        s((u - 178) / 21)
        * s((256 - u) / 22)
        * s((w - 266) / 24)
        * s((351 - w) / 18)
        * s((width - 18) / 17)
    )
    q = points.copy()
    q[:, 0] += (
        gain
        * window
        * np.sign(points[:, 0])
        * 0.001
        * np.exp(-(((w - center + offset) / 10) ** 2))
    )
    return q


def choose(points, faces, views, target, front):
    camera = ear.review.camera(2, views)

    def score(q):
        line = trace(*ear.render(q, faces, views, 2))
        error = abs(target[:MEASURED] - line[:MEASURED]).mean()
        missing = np.count_nonzero(front ^ ear.render(q, faces, views, 0)[1])
        return float(error), int(missing)

    before = score(points)
    results = []
    for offset in (4, 6, 8, 10, 12):
        for gain in (1, 1.5, 2):
            results.append(
                (*score(adjust(points, camera, target, gain, offset)), gain, offset)
            )
    eligible = [row for row in results if row[0] < before[0] and row[1] < before[1]]
    if not eligible:
        raise ValueError("정면과 하악선을 동시에 개선하는 후보가 없습니다.")
    best = min(eligible)
    return adjust(points, camera, target, *best[2:]), {
        "before": before,
        "best": best,
        "trials": results,
    }


def run(root, reference, registration, source, out, workers):
    data = cache.load(root, reference, registration)
    raw = json.loads((root / trial.INPUTS / trial.VIEWS).read_text())
    views = ear.cut.aligned_views(raw)
    target = trace(data[REFERENCE], data[MASK] & data[VISIBLE])
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        front = archive[trial.MASK][0].astype(bool)
    p, f = cache.warp.rim.read_skin(source)
    corrected, report = choose(p, f, views, target, front)

    def apply(points, faces, _):
        if not np.array_equal(points, p) or not np.array_equal(faces, f):
            raise ValueError("두상 입력이 바뀌었습니다.")
        return corrected

    blob = jaw.neck.build((source / jaw.neck.MODEL).read_bytes(), 1, smoother=apply)
    jaw.expression.review(blob, raw, out, workers=workers, enforce_ear_lock=True)
    (out / REPORT).write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "reference", "registration", "source", "out"):
        parser.add_argument(arg, type=Path)
    parser.add_argument(jaw.expression.WORKERS_OPTION, type=int, default=1)
    run(**vars(parser.parse_args()))
