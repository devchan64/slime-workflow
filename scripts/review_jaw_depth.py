"""r27.1 턱선 주변의 AI 추정 깊이와 두 검수 메시의 등고선을 비교한다."""

import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion, maximum_filter, minimum_filter
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    depth_contours as dc,
    geometry,
    head_sheet,
    replay_jaw as jaw,
    surface,
    trial_review as trial,
    work_review as review,
)

SHEET = "jaw-depth.png"
REPORT = "jaw-depth.json"
DEPTH_HASH = "4ee94f229da679e41e077e7664e34816e57bd94d9976b0ee274201385dc12f06"
STEP = 5
AI = (0, 218, 250)
MESH = (255, 155, 30)
BOTH = (255, 255, 255)


def continuous_region(shared, depths, limit=STEP):
    """임의 한 영상이라도 3×3 깊이 범위가 한 등고 간격보다 크면 급경사 후보로 분리한다."""
    keep = binary_erosion(shared)
    for depth in depths:
        span = maximum_filter(depth, size=3) - minimum_filter(depth, size=3)
        keep &= span <= limit
    return keep


def slope_error(delta, shared, mask):
    """6px 중앙차분으로 깊이 상수 오프셋을 제거한다. 경계를 건너는 표본은 버린다."""
    valid = binary_erosion(shared, iterations=3) & mask
    if not valid.any():
        return None
    dx, dy = [
        (np.roll(delta, -3, axis=i) - np.roll(delta, 3, axis=i)) / 6 for i in (1, 0)
    ]
    return float(np.median(np.hypot(dx[valid], dy[valid])))


def compare(relative, arrays, shared, guide):
    """턱 주변을 제외한 기준본에서 한 번만 보정한다. 두 후보의 표본과 등고선 위상을 고정한다."""
    y, x = np.indices(shared.shape)
    xs, ys = np.array(guide).T
    offset = y - np.interp(x, xs, ys)
    window = (x >= xs.min() - 20) & (x <= xs.max() + 20)
    calibration = shared & (y < 230)
    scale, bias = dc.fit_relative_depth(relative, arrays[0], calibration)
    target = relative * scale + bias
    bands = dict(
        jaw=shared & window & (offset >= -28) & (offset < -5),
        junction=shared & window & (abs(offset) <= 5),
        neck=shared & window & (offset > 5) & (offset <= 28),
    )
    continuous = continuous_region(shared, [target, *arrays])
    interior = binary_erosion(continuous, iterations=3)
    line = dc.contour_lines(target, shared, STEP)
    panels = []
    stats = []
    for actual in arrays:
        model = dc.contour_lines(actual, shared, STEP)
        overlay = np.full((*shared.shape, 3), 18, dtype=np.uint8)
        overlay[shared] = 52
        overlay[line] = AI
        overlay[model] = MESH
        overlay[line & model] = BOTH
        panels.append(overlay)
        row = {}
        for name, mask in bands.items():
            if not mask.any():
                continue
            delta = (actual - target)[mask]
            row[name] = dict(
                pixels=int(mask.sum()),
                interiorPixels=int((interior & mask).sum()),
                interiorSlopeError=slope_error(actual - target, continuous, mask),
                slopeError=slope_error(actual - target, shared, mask),
                mae=float(abs(delta).mean()),
                median=float(np.median(delta)),
                aiLineFraction=float(line[mask].mean()),
                meshLineFraction=float(model[mask].mean()),
            )
        stats.append(row)
    return panels, dict(scale=scale, bias=bias, measurements=stats)


def neck_sections(points, faces):
    """r27.1 좌표계에서 세로 절단면과 삼각형의 교선을 구하고 목 앞면만 표본화한다."""
    triangles = points[faces] * 1000
    sections = []
    for x in (-24, -15, 0, 15, 24):
        side = triangles[:, :, 0] < x
        sliced = triangles[side.any(1) & ~side.all(1)]
        following = np.roll(sliced, 1, axis=1)
        crosses = (sliced[:, :, 0] < x) != (following[:, :, 0] < x)
        a, b = sliced[crosses], following[crosses]
        fraction = (x - a[:, 0]) / (b[:, 0] - a[:, 0])
        lines = (a + (b - a) * fraction[:, None]).reshape(-1, 2, 3)
        profile = []
        for y in range(715, 734):
            hits = (lines[:, 0, 1] < y) != (lines[:, 1, 1] < y)
            a, b = lines[hits, 0], lines[hits, 1]
            depth = a[:, 2] + (b[:, 2] - a[:, 2]) * (y - a[:, 1]) / (b[:, 1] - a[:, 1])
            front = depth[(depth > 4) & (depth < 46)]
            if not len(front):
                raise ValueError("목 앞쪽 단면이 끊어져 있습니다.")
            profile.append(float(front.max()))
        sections.append(
            dict(
                xMm=x,
                firstYmm=715,
                stepMm=1,
                zMm=profile,
                peakSecondDifferenceMm=float(abs(np.diff(profile, 2)).max()),
            )
        )
    return sections


def peak_errors(rgb, mask, values, body, guide):
    """최대 오차 열에서 추적선과 실제 전경 하단을 구분해 기록한다."""
    columns, target = jaw.trace(rgb[:, :, 1], mask, guide, mask)
    _, actual = jaw.trace(np.where(body, values, -120), body, guide, mask)
    return trace_peaks(columns, target, actual, mask, body)


def trace_peaks(columns, target, actual, mask, body):
    delta = actual - target
    peak = abs(delta).max()
    return [
        dict(
            x=int(columns[k]),
            referenceY=int(target[k]),
            meshY=int(actual[k]),
            signedErrorPx=int(delta[k]),
            referenceBottom=int(np.flatnonzero(mask[:, columns[k]])[-1]),
            meshBottom=int(np.flatnonzero(body[:, columns[k]])[-1]),
        )
        for k in np.flatnonzero(abs(delta) == peak)
        if peak and mask[:, columns[k]].any() and body[:, columns[k]].any()
    ]


def boundary_changes(columns, traces, masks):
    """원화와 두 후보 모두에서 전경 하단이 유효한 열만 비교한다. 목 하단도 포함되므로 턱선 점수로 합산하지 않는다."""
    x = np.asarray(columns)
    lines = np.asarray(traces, dtype=int)
    bodies = np.asarray(masks, dtype=bool)
    if (
        x.ndim != 1
        or lines.shape != (3, len(x))
        or bodies.ndim != 3
        or bodies.shape[0] != 3
        or not len(x)
        or not np.issubdtype(x.dtype, np.integer)
        or x.min() < 0
        or x.max() >= bodies.shape[2]
    ):
        raise ValueError("원화와 두 후보의 열 및 추적선을 확인하세요.")
    columns_mask = bodies[:, :, x]
    valid = columns_mask.any(axis=1).all(axis=0)
    if not valid.any():
        raise ValueError("공통 전경 열이 없습니다.")
    bottoms = bodies.shape[1] - 1 - columns_mask[:, ::-1].argmax(axis=1)
    trace_errors = lines[1:] - lines[0]
    bottom_errors = bottoms[1:] - bottoms[0]
    trace_delta = abs(trace_errors[1]) - abs(trace_errors[0])
    bottom_delta = abs(bottom_errors[1]) - abs(bottom_errors[0])
    changed = valid & (
        (trace_errors[0] != trace_errors[1]) | (bottom_errors[0] != bottom_errors[1])
    )
    return {
        "validColumns": int(valid.sum()),
        "missingX": x[~valid].tolist(),
        "oppositeX": x[valid & (trace_delta * bottom_delta < 0)].tolist(),
        "changes": [
            {
                "x": int(x[i]),
                "traceY": lines[:, i].tolist(),
                "foregroundBottomY": bottoms[:, i].tolist(),
                "traceErrorPx": trace_errors[:, i].tolist(),
                "bottomErrorPx": bottom_errors[:, i].tolist(),
            }
            for i in np.flatnonzero(changed)
        ],
    }


def run(root, keys, out):
    items = review.entries(root)
    meshes = []
    for key in keys:
        item = items[key]
        views = fixed_views(root, item)
        blob = review.read_asset(root, item, review.MODEL)
        meshes.append(
            surface.read_part(geometry.parse_binary_model(blob, readonly=True), 0)[2:4]
        )
    archive = root / trial.INPUTS / trial.DEPTH / head_sheet.ARCHIVE
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DEPTH_HASH:
        raise ValueError("r27.1 깊이맵을 확인하세요.")
    rows = []
    results = []
    with np.load(archive) as data:
        rgb, mask, depth = (
            data[field] for field in (trial.RGB, trial.MASK, trial.DEPTH)
        )
    for slot, guide in zip(jaw.SLOTS, jaw.GUIDES, strict=True):
        shared = mask[slot].astype(bool)
        arrays = []
        peaks = []
        columns, reference = jaw.trace(
            rgb[slot, :, :, 1], mask[slot], guide, mask[slot]
        )
        traces = [reference]
        bodies = [mask[slot]]
        for points, faces in meshes:
            values, body, _, _ = dc.rasterize(points, faces, slot, views[slot])
            start = (len(body) - head_sheet.SIZE) // 2
            crop = slice(start, start + head_sheet.SIZE)
            shared &= body[crop]
            arrays.append(values[crop])
            bodies.append(body[crop])
            _, line = jaw.trace(
                np.where(body[crop], values[crop], -120), body[crop], guide, mask[slot]
            )
            traces.append(line)
            peaks.append(trace_peaks(columns, reference, line, mask[slot], body[crop]))
        panels, stats = compare(
            depth[slot], arrays, binary_erosion(shared, iterations=4), guide
        )
        results.append(
            {
                "slot": slot,
                "peakErrors": peaks,
                "yaw": views[slot]["yaw"],
                "boundaries": boundary_changes(columns, traces, bodies),
                **stats,
            }
        )
        center = (guide[0][0] + guide[-1][0]) // 2
        rows.append(
            np.hstack(
                [a[236:379, center - 122 : center + 122] for a in [rgb[slot], *panels]]
            )
        )
    sections = [neck_sections(*mesh) for mesh in meshes]
    out.mkdir(exist_ok=False)
    Image.fromarray(np.vstack(rows)).save(out / SHEET)
    (out / REPORT).write_text(
        json.dumps(
            dict(keys=keys, intervalMm=STEP, views=results, sections=sections), indent=2
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("keys", nargs=2)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.root.resolve(), args.keys, args.out)
