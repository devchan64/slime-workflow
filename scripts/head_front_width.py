"""정면에서 드러나는 이마와 하악 외곽만 대칭 보정하고 독립 귀를 배치한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

from scripts.ear_primary_fit import FIRST, GRID, SECOND
from scripts.ear_root_bridge import fair, stage
from workflow.domains.modeling_studio import display_glb, replay_brow

review = stage.review
REGIONS = {"forehead": (32, 171), "jaw": (270, 314)}
FRONT_SHEET = "front.png"
SHADE = "shade.png"


def width(mask):
    return np.where(
        mask.any(1), mask.shape[1] - mask.argmax(1) - mask[:, ::-1].argmax(1), 0
    )


def change(points, views, reference, model):
    origin, axes = review.camera(review.FRONT, views)
    projected = points * 1000 @ axes.T + origin
    y = projected[:, 1]
    adjustment = np.zeros(len(points))
    for start, end in REGIONS.values():
        rows = np.arange(start, end)
        delta = gaussian_filter1d(
            (width(reference)[rows] - width(model)[rows]) * 0.5, 3
        )
        fade = np.clip(np.minimum(y - start + 10, end + 8 - y) / 10, 0, 1)
        radius = np.interp(y, rows, width(model)[rows]) * 0.5
        weight = np.clip(
            (abs(points[:, 0]) * 1000 * axes[0, 0] - radius + 26) / 25, 0, 1
        )
        adjustment += np.interp(y, rows, delta) * fade * weight**2 * (3 - 2 * weight)
    result = points.copy()
    result[:, 0] += np.sign(points[:, 0]) * adjustment / (1000 * axes[0, 0])
    return result


def update(model, part, points):
    faces = part[3]
    stage.surface.write_part(model, part, points, faces)
    normals = stage.surface.calculate_vertex_normals(points, faces)
    for target in part[1][display_glb.TARGETS]:
        offsets = model.read_accessor_values(
            target[stage.geometry.VERTEX_POSITION_FIELD]
        )
        delta = replay_brow.morph_normal_delta(points, faces, normals, offsets)
        target[stage.geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            delta, stage.geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )


def run(root, source, grid, out):
    inputs = root / review.trial.INPUTS
    views = json.loads((inputs / review.trial.VIEWS).read_text())
    with np.load(inputs / review.trial.DEPTH / review.trial.head_sheet.ARCHIVE) as data:
        ref = data[review.trial.MASK][0].astype(bool)
        rgb = data[review.trial.RGB][0]
    model = stage.head_model(root)
    part = stage.surface.read_part(model, 0)
    p, f = part[2:4]

    def render(points):
        return review.projected(points * 1000, f, views, 0, ref.shape)[1]

    before = render(p)
    q = change(p, views, ref, before)
    after = render(q)
    stats = {}
    for label, (start, end) in REGIONS.items():
        stats[label] = [
            float(abs(width(mask) - width(ref))[start:end].mean())
            for mask in (before, after)
        ]
    print(stats, flush=True)
    update(model, part, q)
    _, ear, _, _ = stage.inspect((source / stage.MODEL).read_bytes())
    with np.load(grid / GRID) as a:
        points, faces = fair((q, f), ear, [a[FIRST], a[SECOND]])
    blob = stage.assemble(model, points, faces)
    head, left, right, metrics = stage.inspect(blob)
    metrics["seam"] = stage.ear_seam.inspect([head, left, right])
    metrics["widthMAE"] = stats
    print(metrics, flush=True)
    if not stage.ear_seam.aligned(metrics["seam"]) or np.any(metrics["intersections"]):
        raise ValueError("접합부 오류")
    panel, scores = stage.compare(root, views, (head, left, right))
    metrics["views"] = scores
    metrics["headShiftMm"] = float(abs(q - p).max() * 1000)
    metrics["source"] = source.name
    print(scores, flush=True)
    out.mkdir(exist_ok=False)
    sheet = stage.Image.new("RGB", (828, 414))
    for i, mask in enumerate((before, after)):
        frame = rgb.copy()
        for start, end in REGIONS.values():
            for y in range(start, end):
                for field, color in [(ref, (250, 168, 0)), (mask, (0, 132, 255))]:
                    frame[y, np.flatnonzero(field[y])[[0, -1]]] = color
        sheet.paste(stage.Image.fromarray(frame), (414 * i, 0))
    sheet.save(out / FRONT_SHEET)
    (out / stage.MODEL).write_bytes(blob)
    panel.save(out / stage.CHART)
    (out / stage.METRICS).write_text(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "grid", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
