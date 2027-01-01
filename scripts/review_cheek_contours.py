"""고정 원화와 정적 메시의 볼 등고선을 비교한다. 시점별 공통 깊이 편향은 따로 남긴다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation, binary_erosion

from scripts import review_jaw_depth as jaw
from scripts.review_auricle_fold import visible
from workflow.domains.modeling_studio import depth_contours as dc
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work

SLOTS = (0, 2, 1, 6, 7)
BANDS = {"malar": (790, 807), "middle": (775, 790), "lower": (758, 775)}
STEP = 3
SHEET = "cheeks.png"
REPORT = "cheeks.json"
MIN_COUNT = 40


def zones(xyz):
    x, y, z = np.moveaxis(xyz, -1, 0)
    cheek = (abs(x) >= 28) & (abs(x) < 69) & (z > 32) & (z < 95)
    return {key: cheek & (y >= lo) & (y < hi) for key, (lo, hi) in BANDS.items()}


def inspect(frame, mask, relative, rgb):
    depth, covered, xyz = frame
    shared = binary_erosion(covered & mask & np.isfinite(relative), iterations=3)
    bands = zones(xyz)
    area = np.logical_or.reduce(list(bands.values()))
    calibration = shared & ~binary_dilation(area, iterations=5)
    calibration[230:] = False
    fits = [
        dc.fit_relative_depth(relative, depth, samples)
        for samples in (calibration, shared & ~binary_dilation(area, iterations=5))
    ]
    valid = shared & area
    if valid.sum() < MIN_COUNT:
        raise ValueError("볼의 공통 가시 표본이 부족합니다.")
    refs = []
    for scale, bias in fits:
        ref = scale * relative + bias
        refs.append(ref + np.median((depth - ref)[valid]))
    keep = jaw.continuous_region(shared, [depth, *refs])
    stats = {}
    for key, region in bands.items():
        window = region & keep
        if window.sum() < MIN_COUNT:
            continue
        stats[key] = {"pixels": int(window.sum()), "fits": []}
        for ref in refs:
            delta = depth - ref
            stats[key]["fits"].append(
                {
                    "median": float(np.median(delta[window])),
                    "mae": float(abs(delta[window]).mean()),
                    "slope": jaw.slope_error(delta, keep, window),
                }
            )
    lines = dc.contour_lines(depth, valid, STEP)
    guide = dc.contour_lines(refs[0], valid, STEP)
    overlay = np.full_like(rgb, 23)
    overlay[valid] = 54
    overlay[guide] = jaw.AI
    overlay[lines] = jaw.MESH
    overlay[lines & guide] = jaw.BOTH
    heat = np.full_like(rgb, 23)
    error = np.clip((depth - refs[0]) / 6, -1, 1)
    heat[valid] = np.stack(
        [
            55 + 200 * np.maximum(error, 0),
            55 + error * 0,
            55 + 200 * np.maximum(-error, 0),
        ],
        axis=-1,
    )[valid]
    y, x = np.where(valid)
    mid = [int((a.max() + a.min()) / 2) for a in (y, x)]
    cy, cx = np.clip(mid, [75, 140], [len(mask) - 75, mask.shape[1] - 140])
    return np.hstack(
        [a[cy - 75 : cy + 75, cx - 140 : cx + 140] for a in (rgb, overlay, heat)]
    ), stats


def run(root, key, out):
    item = work.entries(root)[key]
    blob = work.read_asset(root, item, work.MODEL)
    p, f, _ = trial.assembled(blob)
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    archive = inputs / trial.DEPTH / trial.head_sheet.ARCHIVE
    if hashlib.sha256(archive.read_bytes()).hexdigest() != jaw.DEPTH_HASH or [
        v[trial.SLOT] for v in views
    ] != list(range(8)):
        raise ValueError("원화 깊이와 시점 순서를 확인하세요.")
    rows = []
    stats = []
    with np.load(archive) as data:
        masks, depth, rgb = (
            data[trial.MASK].astype(bool),
            data[trial.DEPTH],
            data[trial.RGB],
        )
        for slot in SLOTS:
            panel, measurements = inspect(
                visible(p, f, slot, views[slot]), masks[slot], depth[slot], rgb[slot]
            )
            rows.append(panel)
            stats.append({"view": views[slot], "regions": measurements})
    out.mkdir(exist_ok=False)
    Image.fromarray(np.vstack(rows)).save(out / SHEET)
    (out / REPORT).write_text(
        json.dumps(
            {
                "source": hashlib.sha256(blob).hexdigest(),
                "views": stats,
                "intervalMm": STEP,
            },
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("key")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.root.resolve(), args.key, args.out)
