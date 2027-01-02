"""동일한 원화와 카메라로 두 검수본의 무채색 형상과 윤곽 오차를 비교한다."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion, distance_transform_edt, find_objects, label

from scripts import head_blink_views as blink

REPORT = "pair.json"
SHEET = "pair.png"
EXCESS = (245, 47, 74)
MISSING = (28, 180, 246)


def largest_region(mask):
    """분리된 오차 중 가장 큰 8연결 영역의 픽셀 수와 반열린 범위를 반환한다."""
    labels, count = label(mask, structure=np.ones((3, 3), bool))
    if not count:
        return None
    sizes = np.bincount(labels.ravel())[1:]
    index = int(sizes.argmax())
    y, x = find_objects(labels)[index]
    return {"pixels": int(sizes[index]), "xyxy": [x.start, y.start, x.stop, y.stop]}


def compare(target, frame):
    """두 윤곽에서 상대 윤곽까지의 최근접 거리 표본을 합산한다."""
    visible = frame > 0
    if target.shape != visible.shape or not target.any() or not visible.any():
        raise ValueError(
            "원화와 모델에 같은 크기의 비어 있지 않은 마스크가 필요합니다."
        )
    a, b = (mask ^ binary_erosion(mask) for mask in (target, visible))
    distances = np.concatenate(
        [distance_transform_edt(~a)[b], distance_transform_edt(~b)[a]]
    )
    panel = np.repeat(frame[:, :, None], 3, axis=2)
    panel[visible & ~target] = EXCESS
    panel[target & ~visible] = MISSING
    return panel, {
        "largestExcess": largest_region(visible & ~target),
        "largestMissing": largest_region(target & ~visible),
        "iou": float((target & visible).sum() / (target | visible).sum()),
        "edgeMeanPx": float(distances.mean()),
        "edgeP95Px": float(np.percentile(distances, 95)),
    }


def load_parts(path):
    data = path.read_bytes()
    model = blink.geometry.parse_binary_model(data, readonly=True)
    parts = [
        blink.surface.read_part(model, i)[2:4]
        for i, _ in enumerate(model.collect_mesh_parts())
    ]
    return parts, {
        "file": path.name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "vertices": sum(len(p) for p, _ in parts),
        "views": [],
    }


def run(root, source, before, after, out):
    views = blink.ear.inputs(root, source)[0]
    if [v["slot"] for v in views] != list(range(blink.SLOTS)):
        raise ValueError("8방향 카메라 순서를 확인하세요.")
    models = [load_parts(path) for path in (before, after)]
    trial = blink.ear.review.trial
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        refs, targets = archive[trial.RGB], archive[trial.MASK].astype(bool)
    rows = []
    for slot, view in enumerate(views):
        frames = []
        overlays = []
        for parts, report in models:
            start = perf_counter()
            frame = blink.fresh.render(parts, views, slot)
            elapsed = perf_counter() - start
            overlay, metrics = compare(targets[slot], frame)
            report["views"].append(
                dict(slot=slot, yaw=view["yaw"], renderSeconds=elapsed, **metrics)
            )
            frames.append(np.repeat(frame[:, :, None], 3, axis=2))
            overlays.append(overlay)
        rows.append(np.hstack([refs[slot], *frames, *overlays]))
    for _, report in models:
        report["meanIoU"] = float(np.mean([v["iou"] for v in report["views"]]))
        print(report["file"], report["meanIoU"])
    out.mkdir(exist_ok=False)
    Image.fromarray(np.vstack(rows)).save(out / SHEET)
    (out / REPORT).write_text(
        json.dumps(
            {
                "cameraSource": source.name,
                "before": models[0][1],
                "after": models[1][1],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "before", "after", "out"):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
