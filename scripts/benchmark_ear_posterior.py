"""동일한 귀 후연 후보의 개별 조형과 일괄 조형, 네 시점 확대 검사를 대조한다."""

import argparse
import hashlib
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np

from scripts.review_auricle_fold import visible
from scripts.review_ear_landmarks import (
    CENTERS,
    CROP_HALF,
    CROP_TOP,
    FRONT_CENTER,
    MATCH_ORDER,
    SIDE_SLOT,
    side_posterior,
)
from workflow.domains.modeling_studio import depth_contours as dc
from workflow.domains.modeling_studio import (
    geometry,
    head_sheet,
    lip_profile,
    replay_lid_fit,
    surface,
    trial_review,
    work_review,
)
from workflow.domains.modeling_studio import helix_posterior as ear

LEVELS = (0.2, 0.4, 0.6, 0.8, 1.0)
HEIGHT = 160
RUNS = 3
QUICK_FLAG = "--quick"


def window(slot):
    center = CENTERS.get(slot, FRONT_CENTER)
    return slice(CROP_TOP, CROP_TOP + HEIGHT), slice(
        center - CROP_HALF, center + CROP_HALF
    )


def crop_faces(start, end, faces, slot, view):
    """직교 투영의 선형 이동 구간 전체를 감싸는 면만 원래 순서대로 남긴다."""
    a = dc.project(start, slot, view)[:, :2]
    b = dc.project(end, slot, view)[:, :2]
    rows, cols = window(slot)
    pad = (dc.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2
    lo = np.minimum(a, b)[faces].min(1)
    hi = np.maximum(a, b)[faces].max(1)
    overlap = (hi >= [cols.start - 1, rows.start + pad - 1]) & (
        lo <= [cols.stop, rows.stop + pad]
    )
    return faces[overlap.all(1)]


def fingerprint(array):
    return hashlib.sha256(array.tobytes()).hexdigest()


def measure(points, faces, views, batch):
    start = perf_counter()
    if batch:
        models = list(ear.shape_many(points, faces, views, LEVELS))
    else:
        models = [ear.shape(points, faces, views, s) for s in LEVELS]
    sculpt = perf_counter() - start
    reports = [
        {
            "strength": s,
            "mesh": fingerprint(m),
            "deformation": lip_profile.deformation_report(points, m, faces),
            "views": [],
        }
        for s, m in zip(LEVELS, models, strict=True)
    ]
    for slot in MATCH_ORDER:
        selected = (
            crop_faces(points, models[-1], faces, slot, views[slot]) if batch else faces
        )
        for model, report in zip(models, reports, strict=True):
            frame = visible(model, selected, slot, views[slot])
            crop = window(slot)
            report["views"].append(
                {
                    "slot": slot,
                    "depth": fingerprint(frame[0][crop]),
                    "mask": fingerprint(frame[1][crop]),
                    "xyz": fingerprint(frame[2][crop]),
                }
            )
            if slot == SIDE_SLOT:
                report["posterior"] = side_posterior(frame)
    return {"sculpt": sculpt, "total": perf_counter() - start}, reports


def run(root, *, quick=False):
    source = work_review.entries(root)[ear.SOURCE]
    blob = work_review.read_asset(root, source, work_review.MODEL)
    camera = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    if (
        hashlib.sha256(blob).hexdigest() != ear.DIGEST
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("기준 모델과 고정 카메라를 확인하세요.")
    points, faces = surface.read_part(
        geometry.parse_binary_model(blob, readonly=True), 0
    )[2:4]
    views = json.loads(camera)
    if quick:
        times, candidates = measure(points, faces, views, True)
        for slot_index, slot in enumerate(MATCH_ORDER):
            baseline = visible(points, faces, slot, views[slot])
            crop = window(slot)
            depth = fingerprint(baseline[0][crop])
            mask = fingerprint(baseline[1][crop])
            for item in candidates:
                view = item["views"][slot_index]
                view["sameDepth"] = view["depth"] == depth
                view["sameMask"] = view["mask"] == mask
        return {
            "source": ear.DIGEST,
            "camera": replay_lid_fit.CAMERA_HASH,
            "batchSeconds": [times],
            "candidates": candidates,
        }
    records = {False: [], True: []}
    expected = None
    for i in range(RUNS):
        for batch in (bool(i % 2), not bool(i % 2)):
            times, result = measure(points, faces, views, batch)
            if expected is not None and expected != result:
                raise ValueError("후보 좌표 또는 검수 창의 픽셀 결과가 다릅니다.")
            expected = result
            records[batch].append(times)
            print(i, batch, times, flush=True)
    savings = {
        k: 1
        - median(t[k] for t in records[True]) / median(t[k] for t in records[False])
        for k in times
    }
    return {
        "source": ear.DIGEST,
        "camera": replay_lid_fit.CAMERA_HASH,
        "serialSeconds": records[False],
        "batchSeconds": records[True],
        "medianSavings": savings,
        "candidates": expected,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        QUICK_FLAG,
        action="store_true",
        help="일괄 조형 한 번만 실행하고 시점별 기준본 일치 여부를 표시한다.",
    )
    args = parser.parse_args()
    report = run(args.root.resolve(), quick=args.quick)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
    print(report["batchSeconds"] if args.quick else report["medianSavings"])
