"""동일 시점의 입술·비공·턱 높이를 대조한다. 카메라와 모델은 변경하지 않는다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree

from scripts import review_modeling_lips as lips
from workflow.domains.modeling_studio import replay_jaw, replay_nares

DEPTH_STEP = np.array([0.0, 0.0, 0.001])
MIRROR = np.array([-1.0, 1.0, 1.0])
MIN_RING_VISIBLE = 8
MIN_COLUMNS = 3
CHIN_RADIUS = 8


def nostril_rings(points):
    grid = replay_nares.GRID
    ring = np.r_[grid[:, 0], grid[-1, 1:], grid[-2::-1, -1], grid[0, -2:0:-1]]
    distances, opposite = cKDTree(points).query(points[ring] * MIRROR)
    if distances.max() > 1e-6 or len(np.unique(opposite)) != len(ring):
        raise ValueError("비공 테두리의 대칭 대응을 확인하세요.")
    return ring, opposite


def nose_offsets(projected, faces, rings, reference):
    """비공 중심 부근 암선의 높이는 독립적인 보조 관찰값으로만 기록한다."""
    samples = []
    for ring in rings:
        if lips.visible(projected, faces, ring).sum() < MIN_RING_VISIBLE:
            continue
        x, y = projected[ring, :2].mean(0)
        heights = [
            lips.dark_line(reference, i, round(y))
            for i in range(round(x) - 2, round(x) + 3)
        ]
        valid = [h for h in heights if h is not None]
        if len(valid) >= MIN_COLUMNS:
            samples.append(float(np.median(valid) - y))
    return samples


def chin_offset(row):
    target = np.asarray(row["target"])
    actual = np.asarray(row["actual"])
    center = int(np.median(np.flatnonzero(target == target.max())))
    region = slice(max(0, center - CHIN_RADIUS), center + CHIN_RADIUS + 1)
    return float(np.median((target - actual)[region]))


def run(root, key, output):
    item = lips.work_review.entries(root)[key]
    views = lips.fixed_views(root, item)
    blob = lips.work_review.read_asset(root, item, lips.work_review.MODEL)
    points, faces, _ = lips.trial_review.assembled(blob)
    rings = nostril_rings(points)
    upper, _ = lips.rims(points, faces)
    inputs = root / lips.trial_review.INPUTS
    jaws = {row["slot"]: row for row in replay_jaw.measure(points, faces, inputs)}
    with np.load(inputs / lips.trial_review.DEPTH / lips.head_sheet.ARCHIVE) as sheet:
        reference = sheet[lips.trial_review.RGB]
    results = []
    for slot in lips.SLOTS:
        view = views[slot]
        projection = lips.depth_contours.project(points, slot, view)
        shifted = lips.depth_contours.project(points[upper] + DEPTH_STEP, slot, view)
        delta = shifted - projection[upper]
        projection[:, 1] -= (
            lips.appearance.FRAME_IMAGE_SHAPE[0] - lips.head_sheet.SIZE
        ) // 2
        visible = upper[lips.visible(projection, faces, upper)]
        offsets = []
        for x, y in projection[visible, :2]:
            h = lips.dark_line(reference[slot], round(x), round(y))
            if h is not None:
                offsets.append(h - y)
        jaw = jaws[slot]
        chin = chin_offset(jaw)
        error = np.array(jaw["target"]) - np.array(jaw["actual"])
        lip = float(np.median(offsets)) if offsets else None
        results.append(
            dict(
                slot=slot,
                yaw=view["yaw"],
                elevation=view["elevation"],
                depthStepXpx=float(np.median(delta[:, 0])),
                depthStepMaxAbsYpx=float(abs(delta[:, 1]).max()),
                lipOffsetPx=lip,
                lipSamples=len(offsets),
                nostrilDarkOffsetsPx=nose_offsets(
                    projection, faces, rings, reference[slot]
                ),
                chinOffsetPx=chin,
                jawMAEpx=jaw["meanAbsPx"],
                jawMAEAfterLipShiftPx=float(abs(error - lip).mean())
                if offsets
                else None,
            )
        )
    report = dict(
        reviewId=key,
        sourceHash=item[lips.work_review.MODEL]["sha256"],
        depthStepMm=1000 * DEPTH_STEP[2],
        views=results,
    )
    with output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("key")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.root.resolve(), args.key, args.output)
