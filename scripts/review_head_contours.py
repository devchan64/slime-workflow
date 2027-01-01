"""r27.1 고정 시점에서 두 검수본의 두상·이마·미간·코·턱 등고선을 비교한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import binary_dilation, binary_erosion

from scripts import review_jaw_depth as jaw
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import depth_contours as dc
from workflow.domains.modeling_studio import (
    geometry,
    head_sheet,
    surface,
)
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as review

REPORT = "regions.json"
SHEET = "contours.png"
INTERVALS = {"skull": 9, "forehead": 4, "glabella": 4, "nose": 2, "jaw": 5}
MIN_PIXELS = 32


CALIBRATION_ROWS = 230
GUARD_PX = 5


def sensitivity(frames, relative, shared, name, visible, target):
    """기준본에서 해당 부위를 빼고 다시 정합해 척도와 급경사의 영향을 따로 기록한다."""
    base, other = frames
    excluded = binary_dilation(base[2][name] | other[2][name], iterations=GUARD_PX)
    calibration = shared & ~excluded
    calibration[CALIBRATION_ROWS:] = False
    depths = [frame[0] for frame in frames]
    interior = visible & jaw.continuous_region(shared, [target, *depths])
    stats = {
        "interiorPixels": int(interior.sum()),
        "calibrationPixels": int(calibration.sum()),
        "measurements": [],
    }
    try:
        scale, bias = dc.fit_relative_depth(relative, base[0], calibration)
    except ValueError as error:
        stats["unavailable"] = str(error)
        return stats
    alternate = relative * scale + bias
    stats.update(scale=scale, bias=bias)
    for depth in depths:
        residual = (depth - target)[visible]
        offset = np.median(residual)
        stats["measurements"].append(
            {
                "excludedFitMae": float(abs((depth - alternate)[visible]).mean()),
                "centeredMae": float(abs(residual - offset).mean()),
                "interiorMae": float(abs((depth - target)[interior]).mean())
                if stats["interiorPixels"] >= MIN_PIXELS
                else None,
            }
        )
    return stats


def regions(xyz):
    """부위는 r27.1 기준 메시에서 보이는 표면의 월드 좌표(mm)로 한정한다."""
    x, y, z = np.moveaxis(xyz, -1, 0)
    forehead = (y >= 850) & (y < 908) & (abs(x) < 59) & (z > 48)
    return {
        "skull": (y >= 850) & ~forehead,
        "forehead": forehead,
        "glabella": (abs(x) < 18) & (y >= 822) & (y < 850) & (z > 65),
        "nose": (abs(x) < 20) & (y >= 784) & (y < 822) & (z > 75),
        "jaw": (y >= 728) & (y < 777) & (z > 0) & (z < 84),
    }


def frame(mesh, slot, view):
    points, faces = mesh
    depth, mask, vertices, weights = dc.rasterize(points, faces, slot, view)
    xyz = np.zeros((*mask.shape, 3))
    xyz[mask] = (points[vertices] * weights[:, :, None]).sum(axis=1) * 1000
    start = (len(mask) - head_sheet.SIZE) // 2
    crop = slice(start, start + head_sheet.SIZE)
    return depth[crop], mask[crop], regions(xyz[crop])


def compare(frames, mask, relative):
    """공통 가시 부위만 비교하며 시점별 깊이 환산을 기준본에 고정한다."""
    base, other = frames
    shared = binary_erosion(mask & base[1] & other[1], iterations=3)
    # 턱 조형의 영향을 피하도록 위쪽을 기준으로 한 번만 정합한다.
    scale, bias = dc.fit_relative_depth(
        relative, base[0], shared & (np.indices(mask.shape)[0] < CALIBRATION_ROWS)
    )
    target = relative * scale + bias
    panels = [np.full((*mask.shape, 3), 18, dtype=np.uint8) for _ in frames]
    stats = {}
    for name, interval in INTERVALS.items():
        visible = shared & base[2][name] & other[2][name]
        count = int(visible.sum())
        values = []
        stats[name] = {
            "pixels": count,
            "baselinePixels": int((mask & base[1] & base[2][name]).sum()),
            "measurements": values,
        }
        if count < MIN_PIXELS:
            continue
        stats[name]["sensitivity"] = sensitivity(
            frames, relative, shared, name, visible, target
        )
        ref = dc.contour_lines(target, visible, interval)
        for panel, (depth, _, _) in zip(panels, frames, strict=True):
            lines = dc.contour_lines(depth, visible, interval)
            panel[visible] = 52
            panel[ref] = jaw.AI
            panel[lines] = jaw.MESH
            panel[lines & ref] = jaw.BOTH
            delta = depth - target
            values.append(
                {
                    "mae": float(abs(delta[visible]).mean()),
                    "median": float(np.median(delta[visible])),
                    "slope": jaw.slope_error(delta, visible, visible),
                }
            )
    return panels, {"scale": scale, "bias": bias, "regions": stats}


def run(root, keys, out):
    entries = review.entries(root)
    meshes = []
    hashes = []
    for key in keys:
        item = entries[key]
        views = fixed_views(root, item)
        blob = review.read_asset(root, item, review.MODEL)
        meshes.append(
            surface.read_part(geometry.parse_binary_model(blob, readonly=True), 0)[2:4]
        )
        hashes.append(hashlib.sha256(blob).hexdigest())
    archive = root / trial.INPUTS / trial.DEPTH / head_sheet.ARCHIVE
    if hashlib.sha256(archive.read_bytes()).hexdigest() != jaw.DEPTH_HASH:
        raise ValueError("r27.1 원화 깊이 파일을 확인하세요.")
    with np.load(archive) as data:
        rgb, mask, depth = (data[k] for k in (trial.RGB, trial.MASK, trial.DEPTH))
    rows = []
    reports = []
    for slot, view in enumerate(views):
        panels, stats = compare(
            [frame(mesh, slot, view) for mesh in meshes],
            mask[slot].astype(bool),
            depth[slot],
        )
        rows.append(np.hstack([rgb[slot], *panels]))
        reports.append(dict(slot=slot, yaw=view["yaw"], **stats))
    text = json.dumps(
        {"keys": keys, "hashes": hashes, "intervals": INTERVALS, "views": reports},
        indent=2,
        allow_nan=False,
    )
    out.mkdir(exist_ok=False)
    Image.fromarray(np.vstack(rows)).save(out / SHEET)
    (out / REPORT).write_text(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("keys", nargs=2)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.root.resolve(), args.keys, args.out)
