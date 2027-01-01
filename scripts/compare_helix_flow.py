"""이륜 변형 실험을 별도 폴더에만 남긴다. 퇴행 후보를 검수 목록에 올리지 않는다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts import ear_contour_pins, ear_pair_surface
from scripts import ear_helix_flow as flow
from scripts import ear_rear_contours as rear
from scripts.compare_ear_history import ripple
from scripts.review_ear_rejoin import panel, side_offsets
from scripts.review_ear_spread import edit
from workflow.domains.modeling_studio import ear_cut, geometry, surface
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work

CONTOURS = "contours.png"


def run(
    root,
    out,
    pairs=None,
    gain=0.65,
    depth_gain=0.15,
    ridge_gain=0.0,
    relief=0.0,
    unfold=0.0,
    oblique=0.0,
    reuse=None,
    radius=6.0,
):
    entries = work.entries(root)
    blob = work.read_asset(root, entries[flow.SOURCE], work.MODEL)
    params = flow.PARAMS if pairs is None else {"gain": gain, "depth_gain": depth_gain}
    profile = (
        (flow,) if pairs is None else (ear_pair_surface, json.loads(pairs.read_text()))
    )
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    with np.load(inputs / trial.DEPTH / trial.head_sheet.ARCHIVE) as data:
        mask = data[trial.MASK][rear.REAR].astype(bool)
        relative = data[trial.DEPTH][rear.REAR]
        rgb = data[trial.RGB][rear.REAR]
    base = geometry.parse_binary_model(
        work.read_asset(root, entries[ear_cut.SOURCE], work.MODEL), readonly=True
    )
    target, roi = rear.calibrate(
        rear.render(*surface.read_part(base, 0)[2:4], views), mask, relative
    )
    if pairs is not None:
        initial = rear.render(*trial.assembled(blob)[:2], views)
        profile = (*profile, rear.ridge_offsets(target, roi, initial), target)
        params["ridge_gain"] = ridge_gain
        params["relief"] = relief
        params["unfold"] = unfold
        params["oblique"] = oblique
    if reuse is not None:
        if pairs is None:
            raise ValueError("재사용에는 기준 등고선이 필요합니다.")
        cached = reuse.read_bytes()
        model = geometry.parse_binary_model(cached, readonly=True)
        mesh = surface.read_part(model, len(list(model.collect_mesh_parts())) - 2)[2:4]
        profile = (ear_contour_pins, mesh, profile[1])
        params = {"radius": radius}
    candidate, metrics = edit(blob, params, profile=profile)
    models = [trial.assembled(item)[:2] for item in (blob, candidate)]
    frames = [rear.render(*parts, views) for parts in models]
    common = roi & np.isfinite(frames[0]) & np.isfinite(frames[1])
    ref = ripple(target, mask & np.isfinite(target))
    rows = []
    for item, parts, d in zip((blob, candidate), models, frames, strict=True):
        scores, png = trial.compare(item, inputs)
        rows.append(
            {
                "iou": scores,
                "meanIoU": float(np.mean(scores)),
                "sideOffsetsPx": side_offsets(*parts, views),
                "centerMaePx": rear.ridge_center_error(target, roi, d),
                "rippleMaeMm": float(
                    np.mean(abs((ripple(d, np.isfinite(d)) - ref)[common]))
                ),
            }
        )
    report = {
        "source": flow.DIGEST,
        "parameters": params,
        "deformation": metrics,
        "rear": rear.compare(target, roi, *frames),
        "versions": rows,
        "candidateHash": hashlib.sha256(cached).hexdigest()
        if reuse is not None
        else None,
        "merged": False,
        "registered": False,
    }
    out.mkdir(exist_ok=False)
    (out / trial.REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
    (out / ear_cut.MODEL_FILE).write_bytes(candidate)
    (out / ear_cut.COMPARISON_FILE).write_bytes(png)
    (out / CONTOURS).write_bytes(panel(rgb, mask, [target, *frames]))
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--pairs", type=Path)
    parser.add_argument("--gain", type=float, default=0.65)
    parser.add_argument("--depth-gain", type=float, default=0.15)
    parser.add_argument("--ridge-gain", type=float, default=0.0)
    parser.add_argument("--relief", type=float, default=0.0)
    parser.add_argument("--unfold", type=float, default=0.0)
    parser.add_argument("--oblique", type=float, default=0.0)
    parser.add_argument("--reuse", type=Path)
    parser.add_argument("--radius", type=float, default=6.0)
    args = parser.parse_args()
    run(
        args.root.resolve(),
        args.out,
        args.pairs,
        args.gain,
        args.depth_gain,
        args.ridge_gain,
        args.relief,
        args.unfold,
        args.oblique,
        args.reuse,
        args.radius,
    )
