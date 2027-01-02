"""정면 적층 두상의 동일 연결 구조 후보를 같은 카메라, 원화, 귀 영역으로 비교한다."""

import argparse
import json
from pathlib import Path

import numpy as np

from scripts import head_ear_surface_review as surface
from scripts import head_ear_tilt as tilt
from scripts import head_material_review as material

OBLIQUES = (1, 3, 5, 7)
REPORT = "ear-tradeoff.json"


def regressions(base, candidate):
    problems = []
    for key in ("over90", "over45", "p95", "maePx"):
        if candidate[key] > base[key]:
            problems.append(key)
    for slot, (before, after) in enumerate(
        zip(base["iou"], candidate["iou"], strict=True)
    ):
        if after < before:
            problems.append(f"iou[{slot}]")
    return problems


def run(root, camera, folders, out):
    trial = material.blink.ear.review.trial
    views = material.blink.ear.inputs(root, camera)[0]
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        masks = archive[trial.MASK].astype(bool)
    reports = []
    for folder in folders:
        data = (folder / tilt.helix.MODEL).read_bytes()
        model, part, _ = tilt.helix.prepare(data, 0)
        points, faces = part[2:4]
        if not reports:
            reference = data
            original = faces
            region = faces[surface.ear.influence(points)[faces].any(1)]
        elif not np.array_equal(faces, original):
            raise ValueError("동일한 연결 구조의 두상만 대조하세요.")
        mesh = material.assemble(model)
        scores = []
        for slot, mask in enumerate(masks):
            visible = material.render(mesh, views, slot)[0][:, :, 0] > 0
            scores.append(float((visible & mask).sum() / (visible | mask).sum()))
        entry = {
            "name": folder.name,
            "iou": scores,
            "mean": float(np.mean(scores)),
            "obliqueMean": float(np.mean(np.array(scores)[list(OBLIQUES)])),
            "maePx": tilt.compare(reference, data, views)["after"]["maePx"],
            **surface.angles(points, region),
        }
        if reports:
            entry["regressions"] = regressions(reports[0], entry)
        reports.append(entry)
        print(
            folder.name,
            entry["mean"],
            entry["obliqueMean"],
            entry["maePx"],
            entry["over45"],
            entry["over90"],
            flush=True,
        )
    (out / REPORT).write_text(json.dumps(reports, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("camera", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    run(**vars(parser.parse_args()))
