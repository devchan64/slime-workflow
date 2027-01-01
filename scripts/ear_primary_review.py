"""앞뒤 결합본을 정면·후면·측면에 재투영한다. 높이와 배율을 시점별로 재정합하지 않는다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import binary_erosion, gaussian_filter

from scripts.ear_side_volume import SAMPLES
from scripts.join_ear_contours import SEARCH, SLOTS, trial, warp
from scripts.map_ear_pairs import camera
from scripts.place_ear_profile import ANCHORS, BASE, FACES, SIDE
from workflow.domains.modeling_studio.appearance import visible_triangle_samples

FRONT, REAR = SLOTS
VIEWS = {FRONT: ("Front", 42), REAR: ("Rear mirrored", 42), SIDE: ("Side", 116)}
CHART = "primary.png"


def world(vertices, views):
    front, a = camera(FRONT, views)
    side, b = camera(SIDE, views)
    basis = np.stack([a[0], a[1], b[0]])
    return (vertices - [front[0], front[1], side[0]]) @ np.linalg.inv(basis).T


def projected(points, faces, views, slot, shape):
    origin, axes = camera(slot, views)
    p = points @ axes.T + origin
    index, weights = visible_triangle_samples(p, faces)
    h, w = shape
    index = index[:h, :w]
    mask = index >= 0
    depth = np.zeros(shape)
    depth[mask] = (p[faces[index[mask]], 2] * weights[:h, :w][mask]).sum(axis=1)
    return depth, mask


def outline(mask, slot):
    if slot == SIDE:
        y = np.arange(ANCHORS[0, 0], ANCHORS[-1, 0] + 1)
        return y, PchipInterpolator(ANCHORS[:, 0], ANCHORS[:, 1:])(y)
    line = warp.exposed_outline(mask, *SEARCH)
    return line[:, 1].astype(int), line[:, :1]


def relief(field, mask):
    def average(sigma):
        return gaussian_filter(
            np.where(mask, field, 0.0).astype(float), sigma
        ) / np.maximum(1e-9, gaussian_filter(mask.astype(float), sigma))

    return average(1) - average(5)


def assess(rgb, reference, mask, depth, valid, slot):
    label, start = VIEWS[slot]
    rows, target = outline(mask, slot)
    model_rows = np.flatnonzero(valid.any(axis=1))
    bounds = np.column_stack(
        [valid.argmax(1), valid.shape[1] - 1 - valid[:, ::-1].argmax(1)]
    )
    keep = valid[rows].any(axis=1)
    if not keep.any():
        raise ValueError("원화와 겹치는 높이가 없습니다.")
    errors = abs(bounds[rows[keep], : target.shape[1]] - target[keep])
    common = mask.astype(bool) & valid & np.isfinite(reference)
    inner = binary_erosion(common, iterations=3)
    if inner.sum() < 50:
        raise ValueError("공통 내부 깊이 표본 부족")
    fields = [relief(field, common) for field in (reference, depth)]
    corr = float(np.corrcoef(*(field[inner] for field in fields))[0, 1])
    stats = {
        "edgeMAE": errors.mean(0).tolist(),
        "heightDelta": [int(model_rows[i] - rows[i]) for i in (0, -1)],
        "missingRows": int(sum(~keep)),
        "localDepthCorrelation": corr,
        "pixels": int(inner.sum()),
    }
    panel = Image.new("RGB", (900, 434), "#142333")
    pen = ImageDraw.Draw(panel)
    box = (start, 150, start + 100, 282)
    panel.paste(Image.fromarray(rgb).crop(box).resize((300, 396)), (0, 36))
    pen.text((6, 10), label, fill="white")
    for x in target.T:
        pen.line(
            [
                (3 * (u - start) + 1, 37 + 3 * (y - 150))
                for u, y in zip(x, rows, strict=True)
            ],
            fill="#ffdc42",
            width=3,
        )
    for x in bounds.T:
        pen.line(
            [(3 * (x[y] - start) + 1, 37 + 3 * (y - 150)) for y in model_rows],
            fill="#00dfff",
            width=2,
        )
    for i, (field, title) in enumerate(
        zip(fields, ("Reference detail", "Mesh detail"), strict=True), 1
    ):
        limit = max(np.percentile(abs(field[inner]), 95), 1e-9)
        gray = np.where(common, np.clip(128 + field / limit * 105, 20, 240), 10).astype(
            np.uint8
        )
        panel.paste(Image.fromarray(gray).crop(box).resize((300, 396)), (i * 300, 36))
        pen.text((i * 300 + 6, 10), title, fill="white")
    return panel, stats


def run(root, candidate, out):
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    with np.load(candidate / SAMPLES) as data:
        points = world(data[BASE], views)
        faces = data[FACES]
    chart = Image.new("RGB", (900, 1302))
    report = {}
    with np.load(inputs / trial.DEPTH / trial.head_sheet.ARCHIVE) as archive:
        for i, slot in enumerate(VIEWS):
            rgb, ref, mask = [
                archive[k][slot] for k in (trial.RGB, trial.DEPTH, trial.MASK)
            ]
            depth, valid = projected(points, faces, views, slot, mask.shape)
            values = (rgb, ref, mask, depth, valid)
            if slot == REAR:
                values = tuple(v[:, ::-1] for v in values)
            panel, report[slot] = assess(*values, slot)
            chart.paste(panel, (0, 434 * i))
    out.mkdir(exist_ok=False)
    chart.save(out / CHART)
    (out / trial.REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "candidate", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
