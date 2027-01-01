"""원화 단독 귀의 조형 강도를 고정 표본에서 비교하고 깊이 재사용의 동등성을 확인한다."""

import argparse
import hashlib
import json
from itertools import product
from pathlib import Path
from time import perf_counter
import numpy as np
from scipy.ndimage import binary_erosion
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    depth_contours as dc,
    fresh_ear,
    fresh_face,
    geometry,
    head_sheet,
    surface,
    trial_review as trial,
    work_review,
)
from workflow.domains.modeling_studio.head_sequence import DEPTH_HASH

FAST_OPTION = "--cached-only"
GRID = ((0.2, 0.45, 0.7), (0.35, 0.6, 0.85), (0.35, 0.65, 0.95))
ZERO = (0.0, 0.0, 0.0)
MIN_PIXELS = 10
TOLERANCE_MM = 0.025


def render(points, faces, slot, view):
    depth, mask, *_ = dc.rasterize(points, faces, slot, view)
    start = (len(mask) - head_sheet.SIZE) // 2
    return np.where(mask, depth, -np.inf)[start : start + head_sheet.SIZE]


def split_faces(points, faces):
    """단일 강도별 영향을 합집합으로 구해 상쇄 변위가 있는 면도 다시 그린다."""
    moved = np.zeros(len(points), dtype=bool)
    for amounts in np.eye(3).tolist():
        moved |= (points != fresh_ear.shape(points, amounts)).any(1)
    dynamic = moved[faces].any(1)
    ids, indices = np.unique(faces[dynamic].ravel(), return_inverse=True)
    return faces[~dynamic], ids, indices.reshape(-1, 3)


def cached_frames(points, faces, views):
    fixed, ids, patch = split_faces(points, faces)
    background = [render(points, fixed, i, v) for i, v in enumerate(views)]

    def frames(candidate):
        return [
            np.maximum(background[i], render(candidate[ids], patch, i, v))
            for i, v in enumerate(views)
        ]

    return frames


def calibrate(before, after, masks, depth):
    regions = []
    for i, (a, b) in enumerate(zip(before, after, strict=True)):
        valid = np.isfinite(a) & np.isfinite(b) & masks[i]
        changed = np.zeros_like(valid)
        changed[valid] = abs(a[valid] - b[valid]) > TOLERANCE_MM
        use = changed & binary_erosion(valid, iterations=2)
        if use.sum() < MIN_PIXELS:
            continue
        scale, offset = dc.fit_relative_depth(
            depth[i], a, binary_erosion(valid & ~changed, iterations=5)
        )
        regions.append((i, use, depth[i][use] * scale + offset))
    if not regions:
        raise ValueError("귀의 고정 검수 영역이 없습니다.")
    return regions


def evaluate(frames, regions):
    errors = []
    for slot, use, target in regions:
        delta = frames[slot][use] - target
        if not np.isfinite(delta).all():
            raise ValueError("고정 검수 영역이 비었습니다.")
        errors.append(float(np.mean(abs(delta - np.median(delta)))))
    return errors


def stored_points(points, setting):
    """GLB 위치 속성에 저장하고 재로딩한 정밀도로 검수한다."""
    return fresh_ear.shape(points, setting).astype(np.float32).astype(np.float64)


def run(root, *, verify=True):
    item = work_review.entries(root)[fresh_ear.SOURCE]
    views = fixed_views(root, item)
    raw = work_review.read_asset(root, item, work_review.MODEL)
    archive = root / trial.INPUTS / trial.DEPTH / head_sheet.ARCHIVE
    if (
        hashlib.sha256(raw).hexdigest() != fresh_face.RESULT_HASH
        or hashlib.sha256(archive.read_bytes()).hexdigest() != DEPTH_HASH
    ):
        raise ValueError("기준 두상과 깊이 캐시를 확인하세요.")
    with np.load(archive) as sheet:
        masks = sheet[trial.MASK].astype(bool)
        depth = sheet[trial.DEPTH]
    points, faces = surface.read_part(
        geometry.parse_binary_model(raw, readonly=True), 0
    )[2:4]
    amounts = list(dict.fromkeys([ZERO, fresh_ear.DEFAULT, *product(*GRID)]))
    start = perf_counter()
    cached = cached_frames(points, faces, views)
    setup = perf_counter() - start

    def full(candidate):
        return [render(candidate, faces, i, v) for i, v in enumerate(views)]

    start = perf_counter()
    regions = calibrate(
        full(points), full(stored_points(points, fresh_ear.DEFAULT)), masks, depth
    )
    calibration = perf_counter() - start
    rows = []
    for setting in amounts:
        times = []
        results = []
        for draw in (full, cached) if verify else (cached,):
            start = perf_counter()
            frames = draw(stored_points(points, setting))
            errors = evaluate(frames, regions)
            times.append(perf_counter() - start)
            results.append((frames, errors))
        if verify and any(
            not np.array_equal(a, b)
            for a, b in zip(results[0][0], results[1][0], strict=True)
        ):
            raise ValueError(f"전체 렌더와 부분 렌더가 다릅니다. {setting}")
        rows.append(
            dict(
                strengths=setting,
                errors=errors,
                mean=float(np.mean(errors)),
                fullSeconds=times[0] if verify else None,
                cachedSeconds=times[-1],
            )
        )
    return dict(
        sourceHash=fresh_face.RESULT_HASH,
        setupSeconds=setup,
        calibrationSeconds=calibration,
        verified=verify,
        slots=[i for i, _, _ in regions],
        counts=[int(m.sum()) for _, m, _ in regions],
        rows=rows,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(FAST_OPTION, action="store_true")
    args = parser.parse_args()
    report = run(args.root.resolve(), verify=not args.cached_only)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
