"""동일한 원화 카메라로 중립 두상의 기본 재질·무채색·실루엣을 대조한다."""

import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import head_expression_preview as expression
from scripts import head_material_review as material
from workflow.domains.modeling_studio import work_review as work

trial = material.blink.ear.review.trial
SIZE = material.SIZE
SLOTS = material.blink.SLOTS
BASELINE = "head-r27.98"
REPORT = "eight.json"
REGISTER = "--register"
PREFIX = "head-eight-"
FILES = {
    work.MODEL: "model.glb",
    work.SILHOUETTE_VIEWS: "views.png",
    work.COMPARISON: "materials.png",
    work.COMBINED_POSES: "expressions.png",
}
FOLDER = "reviews"


def compare_masks(reference, current, baseline):
    """세 마스크를 같은 좌표에서 비교하고 원화보다 튀어나온 부분과 모자란 부분을 나눈다."""
    if (
        reference.ndim != 2
        or not reference.any()
        or any(
            a.shape != reference.shape or a.dtype != bool
            for a in (reference, current, baseline)
        )
    ):
        raise ValueError("동일 크기의 실루엣 마스크가 필요합니다.")

    def score(mask):
        return float((reference & mask).sum() / (reference | mask).sum())

    return {
        "iou": score(current),
        "baselineIoU": score(baseline),
        "extraPx": int((current & ~reference).sum()),
        "missingPx": int((reference & ~current).sum()),
    }


def evaluate(root, blob):
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    if [v["slot"] for v in views] != list(range(SLOTS)):
        raise ValueError("8방향 카메라의 순서를 확인하세요.")
    previous = work.read_asset(root, work.entries(root)[BASELINE], work.MODEL)
    meshes = [
        material.assemble(work.parse_binary_model(b, readonly=True), use_materials=True)
        for b in (previous, blob)
    ]
    with np.load(inputs / trial.DEPTH / trial.head_sheet.ARCHIVE) as archive:
        references = archive[trial.RGB]
        masks = archive[trial.MASK].astype(bool)
    sheets = {
        kind: Image.new("RGB", (4 * SIZE, 6 * SIZE))
        for kind in (work.SILHOUETTE_VIEWS, work.COMPARISON)
    }
    records = []
    for slot, view in enumerate(views):
        before = material.render(meshes[0], views, slot)[0]
        gray, color, _, back, _ = material.render(meshes[1], views, slot)
        ref = references[slot]
        mask = masks[slot]
        visible = gray[:, :, 0] > 0
        stats = compare_masks(mask, visible, before[:, :, 0] > 0)
        records.append(
            {"slot": slot, "yaw": view["yaw"], "backPixels": int(back.sum()), **stats}
        )
        overlay = ref.copy()
        overlay[visible & ~mask] = [245, 47, 74]
        overlay[mask & ~visible] = [28, 180, 246]
        for key, tiles in (
            (work.SILHOUETTE_VIEWS, (ref, gray, overlay)),
            (work.COMPARISON, (ref, gray, color)),
        ):
            for row, tile in enumerate(tiles):
                sheets[key].paste(
                    Image.fromarray(tile),
                    (SIZE * (slot % 4), SIZE * (3 * (slot // 4) + row)),
                )
    return sheets, {
        "sourceHash": hashlib.sha256(blob).hexdigest(),
        "baselineHash": hashlib.sha256(previous).hexdigest(),
        "views": records,
        "meanIoU": float(np.mean([v["iou"] for v in records])),
        "baselineMean": float(np.mean([v["baselineIoU"] for v in records])),
    }


def run(root, candidate, revision, register=False):
    if not trial.REVISION.fullmatch(revision):
        raise ValueError("검수 리비전 형식을 확인하세요.")
    out = root / FOLDER / revision
    blob = (candidate / FILES[work.MODEL]).read_bytes()
    sheets, stats = evaluate(root, blob)
    record = {
        "label": f"두상·복합 표정 · 8방향 · {revision}",
        "slots": list(range(SLOTS)),
        "meanIoU": stats["meanIoU"],
    }
    payloads = {work.MODEL: blob}
    for key, image in sheets.items():
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        payloads[key] = buffer.getvalue()
    chart = candidate / expression.CHART
    if chart.is_file():
        payloads[work.COMBINED_POSES] = chart.read_bytes()
    for key, data in payloads.items():
        record[key] = trial.store_file(root, out / FILES[key], data)
    trial.store_file(root, out / REPORT, json.dumps(stats, indent=2).encode())
    if register:
        work.register(root, {PREFIX + revision: record})
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("revision")
    parser.add_argument(REGISTER, action="store_true")
    print(json.dumps(run(**vars(parser.parse_args()))))
