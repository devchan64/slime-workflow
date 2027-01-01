"""서로 다른 위상의 귀를 동일 카메라·공통 가시 영역에서 비교한다. 원본은 읽기만 한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import binary_erosion, gaussian_filter

from scripts import ear_rear_contours as rear
from scripts.review_auricle_fold import MIN_PIXELS, REGIONS, visible
from workflow.domains.modeling_studio import (
    depth_contours,
    facial_detail,
)
from workflow.domains.modeling_studio import trial_review as trial


def measure(frames, target, masks):
    """모든 후보가 공유하는 표본과 각 후보에서 보이는 면적을 함께 남긴다."""
    common = np.logical_and.reduce(masks)
    count = int(common.sum())
    result = {"count": count, "visible": [int(m.sum()) for m in masks]}
    if count >= MIN_PIXELS:
        residual = np.stack([d[common] - target[common] for d, _, _ in frames])
        bias = np.median(residual, axis=1)
        result.update(
            maeMm=np.mean(abs(residual), axis=1).tolist(),
            biasMm=bias.tolist(),
            centeredMaeMm=np.mean(abs(residual - bias[:, None]), axis=1).tolist(),
        )
    return result


def ripple(depth, mask):
    """가림 경계 바깥을 제외한 3px 척도의 국소 깊이 편차를 계산한다."""
    blur = gaussian_filter(np.where(mask, depth, 0.0), 3)
    mass = gaussian_filter(mask.astype(float), 3)
    return depth - blur / np.maximum(mass, 1e-9)


def compare_view(frames, relative, mask, slot):
    base, valid, xyz = frames[0]
    valid = binary_erosion(valid & mask & np.isfinite(relative), iterations=3)
    scale, offset = depth_contours.fit_relative_depth(
        relative, base, valid & (xyz[:, :, 0] < 50)
    )
    target = relative * scale + offset
    masks = [
        binary_erosion(m & mask, iterations=2) & np.isfinite(target)
        for _, m, _ in frames
    ]
    regions = {}
    for name in REGIONS:
        center, radius = facial_detail.PATCHES[name]
        areas = [
            m & (np.sum(((pos - center) / radius) ** 2, axis=2) < 1)
            for m, (_, _, pos) in zip(masks, frames)
        ]
        regions[name] = measure(frames, target, areas)
    result = {"regions": regions}
    if slot == rear.REAR:
        target, roi = rear.calibrate(
            np.where(frames[0][1], base, np.nan), mask, relative
        )
        areas = [m & roi for m in masks]
        result.update(rear=measure(frames, target, areas))
        residuals = [(ripple(d, m), m, None) for d, m, _ in frames]
        result.update(
            rearRipple=measure(
                residuals, ripple(target, mask & np.isfinite(target)), areas
            )
        )
    return result


def run(root, paths):
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    if [v[trial.SLOT] for v in views] != list(range(trial.VIEW_COUNT)):
        raise ValueError("8방향 고정 카메라 순서를 확인하세요.")
    models, sources = [], []
    for path in paths:
        blob = path.read_bytes()
        models.append(trial.assembled(blob)[:2])
        sources.append(
            {
                "path": str(path.relative_to(root)),
                "sha256": hashlib.sha256(blob).hexdigest(),
            }
        )
    rows = []
    with np.load(inputs / trial.DEPTH / trial.head_sheet.ARCHIVE) as data:
        masks, depth = data[trial.MASK].astype(bool), data[trial.DEPTH]
        for slot, view in enumerate(views):
            frames = [visible(p, f, slot, view) for p, f in models]
            rows.append(compare_view(frames, depth[slot], masks[slot], slot))
    return {"sources": sources, "views": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("models", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(run(args.root, args.models), allow_nan=False))
