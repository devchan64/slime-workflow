"""고정 두상 렌더를 재사용해 미접합 귀의 대칭 배치 후보를 비교한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from scripts import ear_rear_contours as rear
from scripts import stage_ear_placement as stage
from scripts.benchmark_fresh_ear import render
from scripts.ear_section_trace import rising_edge
from scripts.review_ear_landmarks import (
    CENTERS,
    CROP_HALF,
    CROP_TOP,
    SIDE_POSTERIOR,
    SIDE_SLOT,
)
from workflow.domains.modeling_studio import (
    geometry,
    surface,
)
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work
from workflow.domains.modeling_studio.ear_seam import seam_hits

SOURCE = "ear-placement-r27.140"
STEPS = (0.5, 0.5, 0.5, 1.0, 1.0, 1.0)


def poses():
    yield np.zeros(6)
    for axis, step in enumerate(STEPS):
        for amount in (-2, -1, 1, 2):
            yield np.eye(6)[axis] * step * amount


def side_errors(frame):
    center = CENTERS[SIDE_SLOT]
    errors = []
    for row, x in SIDE_POSTERIOR:
        line = frame[CROP_TOP + row, center - CROP_HALF : center]
        edge = rising_edge(line, np.isfinite(line))
        errors.append(None if edge is None else abs(edge[0] - x))
    return errors


def evaluate(root, settings):
    entries = work.entries(root)
    blob = work.read_asset(root, entries[SOURCE], work.MODEL)
    model = geometry.parse_binary_model(blob, readonly=True)
    parts = list(model.collect_mesh_parts())
    head = surface.read_part(model, 0)[2:4]
    boundary = cKDTree(stage.rim(*head))
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    with np.load(inputs / trial.DEPTH / trial.head_sheet.ARCHIVE) as data:
        masks = data[trial.MASK].astype(bool)
        relative = data[trial.DEPTH][rear.REAR]
    fixed = trial.assembled(
        work.read_asset(root, entries[stage.review.OPENED], work.MODEL)
    )[:2]
    background = [render(*fixed, i, v) for i, v in enumerate(views)]
    ears = []
    for sign, (node, _, local, faces) in zip(stage.SIDES, parts[-2:], strict=True):
        if model.nodes[node][stage.NAME] != stage.SIDES[sign]:
            raise ValueError("독립 귀 노드를 확인하세요.")
        ears.append(
            (
                sign,
                np.array(model.nodes[node][geometry.NODE_POSITION_FIELD]),
                local,
                faces,
                stage.rim(local, faces),
            )
        )
    reference = geometry.parse_binary_model(
        work.read_asset(root, entries[stage.ear_cut.SOURCE], work.MODEL), readonly=True
    )
    target, roi = rear.calibrate(
        rear.render(*surface.read_part(reference, 0)[2:4], views),
        masks[rear.REAR],
        relative,
    )
    for setting in settings:
        images = [frame.copy() for frame in background]
        gaps = []
        crossings = []
        for sign, pivot, local, faces, edge in ears:
            pose = stage.placement(sign, pivot, setting[:3], setting[3:])
            rot = Rotation.from_quat(pose[geometry.NODE_ROTATION_FIELD])
            xyz = rot.apply(local) + pose[geometry.NODE_POSITION_FIELD]
            gaps.extend(
                boundary.query(rot.apply(edge) + pose[geometry.NODE_POSITION_FIELD])[0]
                * 1000
            )
            crossings.append(seam_hits(head, xyz, faces))
            for i, view in enumerate(views):
                np.maximum(images[i], render(xyz, faces, i, view), out=images[i])
        scores = [
            float((np.isfinite(im) & mask).sum() / (np.isfinite(im) | mask).sum())
            for im, mask in zip(images, masks, strict=True)
        ]
        valid = roi & np.isfinite(images[rear.REAR])
        try:
            center = rear.ridge_center_error(target, roi, images[rear.REAR])
        except ValueError:
            center = None
        yield {
            "pose": list(setting),
            "side": side_errors(images[SIDE_SLOT]),
            "iou": scores,
            "mean": float(np.mean(scores)),
            "gapMax": float(max(gaps)),
            "crossings": crossings,
            "rearSamples": int(valid.sum()),
            "rearMae": float(np.mean(abs(target[valid] - images[rear.REAR][valid]))),
            "ridgePx": center,
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.output.open("x") as stream:
        for record in evaluate(args.root.resolve(), poses()):
            print(json.dumps(record, allow_nan=False), file=stream, flush=True)
