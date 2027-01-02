"""저장된 카메라 8개에서 눈 개폐와 원화 실루엣을 비교한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import head_mapped_ear as ear
from scripts import rebuild_front_head as fresh
from workflow.domains.modeling_studio import (
    display_glb,
    geometry,
    modeling,
    replay_lids,
    surface,
)

REPORT = "views.json"
SHEET = "views.png"
EYES = "eyes.png"
SLOTS = 8
SIZE = 414


def evaluate(parts, closed, views, archive, closed_parts=None):
    if [view["slot"] for view in views] != list(range(SLOTS)):
        raise ValueError("8방향 카메라 순서를 확인하세요.")
    sheet = Image.new("RGB", (SIZE * 4, SIZE * 6))
    eyes = Image.new("RGB", (276 * 3, 80 * 5))
    records = []
    p, f = parts[0]
    for slot, view in enumerate(views):
        rgb = archive[ear.review.trial.RGB][slot]
        target = archive[ear.review.trial.MASK][slot].astype(bool)
        image = fresh.render(parts, views, slot)
        visible = image > 0
        iou = float((target & visible).sum() / (target | visible).sum())
        overlay = rgb.copy()
        overlay[visible & ~target] = [245, 47, 74]
        overlay[target & ~visible] = [28, 180, 246]
        for j, panel in enumerate((rgb, image, overlay)):
            sheet.paste(
                Image.fromarray(panel),
                (SIZE * (slot % 4), SIZE * (3 * (slot // 4) + j)),
            )
        eye_depth = [
            ear.review.projected(q * 1000, faces, views, slot, target.shape)
            for q, faces in parts[1:3]
        ]
        counts = []
        for points in (p, closed):
            depth, mask = ear.review.projected(
                points * 1000, f, views, slot, target.shape
            )
            counts.append(
                [
                    int((valid & (~mask | (field > depth))).sum())
                    for field, valid in eye_depth
                ]
            )
        if slot in (0, 1, 2, 6, 7):
            shut = fresh.render(closed_parts or [(closed, f), *parts[1:]], views, slot)
            row = (0, 1, 2, 6, 7).index(slot)
            for j, panel in enumerate((rgb, image, shut)):
                eyes.paste(Image.fromarray(panel[151:231, 69:345]), (276 * j, 80 * row))
        records.append(
            {
                "slot": slot,
                "yaw": view["yaw"],
                "iou": iou,
                "openPx": counts[0],
                "closedPx": counts[1],
            }
        )
    return sheet, eyes, records


def run(root, source, candidate, out):
    views, _, _ = ear.inputs(root, source)
    model = geometry.parse_binary_model(
        (candidate / ear.stage.MODEL).read_bytes(), readonly=True
    )
    head = surface.read_part(model, 0)
    mesh = model.meshes[model.nodes[head[0]]["mesh"]]
    names = mesh["extras"][modeling.MORPH_NAMES]
    targets = head[1][display_glb.TARGETS]
    closed = head[2].copy()
    for name in replay_lids.BLINK_NAMES:
        closed += model.read_accessor_values(
            targets[names.index(name)][geometry.VERTEX_POSITION_FIELD]
        )
    parts = [
        surface.read_part(model, i)[2:4]
        for i in range(len(list(model.collect_mesh_parts())))
    ]
    closed_parts = [(closed, head[3]), *parts[1:]]
    for index in range(1, len(parts)):
        node, prim, p, f, _ = surface.read_part(model, index)
        mesh = model.meshes[model.nodes[node]["mesh"]]
        names = mesh.get("extras", {}).get(modeling.MORPH_NAMES, [])
        for name, target in zip(names, prim.get(display_glb.TARGETS, []), strict=True):
            if name in replay_lids.BLINK_NAMES:
                p = p + model.read_accessor_values(
                    target[geometry.VERTEX_POSITION_FIELD]
                )
        closed_parts[index] = (p, f)
    trial = ear.review.trial
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        sheet, eyes, records = evaluate(parts, closed, views, archive, closed_parts)
    report = {"meanIoU": float(np.mean([r["iou"] for r in records])), "views": records}
    out.mkdir(exist_ok=False)
    sheet.save(out / SHEET)
    eyes.save(out / EYES)
    (out / REPORT).write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "candidate", "out"):
        parser.add_argument(arg, type=Path)
    run(**vars(parser.parse_args()))
