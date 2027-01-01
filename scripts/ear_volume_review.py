"""앞·측면 좌표로 복원한 귀를 고정된 사선 카메라에 투영한다. 두상 가림은 제외한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scripts.ear_side_volume import BASE, DATA, FACES, SAMPLES, SIDE, trial
from scripts.map_ear_pairs import camera
from workflow.domains.modeling_studio.appearance import visible_triangle_samples

# r27.1 원화에 직접 표시한 높이별 외곽. 얼굴 쪽 접합부는 추정값이다.
OUTLINES = {
    1: [
        (172, 87, 101),
        (178, 76, 114),
        (189, 69, 122),
        (203, 66, 124),
        (217, 68, 123),
        (230, 73, 127),
        (243, 82, 131),
        (256, 96, 134),
        (264, 109, 131),
        (267, 116, 126),
    ],
    3: [
        (164, 274, 284),
        (172, 261, 292),
        (185, 251, 293),
        (199, 245, 291),
        (213, 243, 286),
        (227, 244, 285),
        (241, 249, 283),
        (255, 259, 283),
        (264, 270, 280),
    ],
}
SHEET = "oblique.png"
FRONT = 0
MARGIN = 5


def reconstruct(vertices, views):
    """정면의 x,y와 측면의 x를 동시에 만족하는 월드 좌표(mm)를 구한다."""
    front, a = camera(FRONT, views)
    side, b = camera(SIDE, views)
    basis = np.stack([a[0], a[1], b[0]])
    return (vertices - [front[0], front[1], side[0]]) @ np.linalg.inv(basis).T


def render(points, faces, slot, views):
    origin, axes = camera(slot, views)
    p = points @ axes.T + origin
    index, weights = visible_triangle_samples(p, faces)
    valid = index >= 0
    d = np.zeros(valid.shape)
    d[valid] = (p[faces[index[valid]], 2] * weights[valid]).sum(1)
    return valid, d


def review(rgb, depth, frames, anchors, slot):
    y, left, right = np.array(anchors).T
    rows = np.arange(y.min(), y.max() + 1)
    target = np.column_stack([np.interp(rows, y, line) for line in (left, right)])
    x = np.arange(depth.shape[1])
    inside = (x >= target[:, 0, None] + MARGIN) & (x <= target[:, 1, None] - MARGIN)
    shared = inside.copy()
    for mask, _ in frames:
        shared &= mask[rows]

    def residual(values):
        data = values[rows][shared]
        j, i = np.where(shared)
        design = np.stack([i, j, np.ones_like(i)], axis=1)
        return data - design @ np.linalg.lstsq(design, data, rcond=None)[0]

    ref = residual(depth)
    start = 40 if slot == 1 else 195
    image = Image.new("RGB", (1080, 420), "#102030")
    pen = ImageDraw.Draw(image)
    for i, title in enumerate(("Reference", "Placed", "Volume")):
        image.paste(
            Image.fromarray(rgb)
            .crop((start, 150, start + 120, 278))
            .resize((360, 384)),
            (360 * i, 36),
        )
        pen.text((360 * i + 10, 10), f"{title} / view {slot}", fill="white")
        for line in target.T:
            pen.line(
                [
                    (360 * i + 3 * (u - start) + 1, 37 + 3 * v - 450)
                    for u, v in zip(line, rows, strict=True)
                ],
                fill="#ffdf57",
                width=2,
            )
    scores = []
    for i, (mask, actual) in enumerate(frames, 1):
        valid = mask.any(axis=1)
        bounds = np.stack(
            [mask.argmax(1), mask.shape[1] - 1 - mask[:, ::-1].argmax(1)], axis=1
        )
        for line in bounds.T:
            pen.line(
                [
                    (360 * i + 3 * (line[v] - start) + 1, 37 + 3 * v - 450)
                    for v in np.flatnonzero(valid)
                ],
                fill="#00dfff",
                width=3,
            )
        keep = valid[rows]
        scores.append(
            {
                "edgeMAE": abs(bounds[rows][keep] - target[keep]).mean(0).tolist(),
                "missingRows": int(sum(~keep)),
                "coverage": float(mask[rows][inside].mean()),
                "depthCorrelation": float(np.corrcoef(ref, residual(actual))[0, 1])
                if len(ref) > 10
                else None,
            }
        )
    return image, {
        "sharedPixels": int(shared.sum()),
        "referencePixels": int(inside.sum()),
        "scores": scores,
    }


def run(root, source, candidate, out):
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    meshes = []
    for path in (source / DATA, candidate / SAMPLES):
        with np.load(path) as model:
            meshes.append((reconstruct(model[BASE], views), model[FACES]))
    report = {}
    canvas = Image.new("RGB", (1080, 840))
    with np.load(inputs / trial.DEPTH / trial.head_sheet.ARCHIVE) as data:
        for i, (slot, anchors) in enumerate(OUTLINES.items()):
            frames = [render(p, f, slot, views) for p, f in meshes]
            chart, report[slot] = review(
                data[trial.RGB][slot], data[trial.DEPTH][slot], frames, anchors, slot
            )
            canvas.paste(chart, (0, i * 420))
    out.mkdir(exist_ok=False)
    canvas.save(out / SHEET)
    (out / trial.REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "candidate", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
