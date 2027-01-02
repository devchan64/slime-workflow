"""정면에서 눈 감기 단계별 속눈썹과 안구의 실제 노출 면적을 비교한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import head_material_review as materials
from scripts.head_blink_lashes import LASH_PARTS, MODEL
from workflow.domains.modeling_studio import (
    appearance,
    geometry,
)
from workflow.domains.modeling_studio import face_motion_review as motion

ZOOM = 4
EYE_PARTS = (1, 2)
STEPS = tuple(i / 8 for i in range(9))
CHART = "lash-comparison.png"
REPORT = "lash-exposure.json"


def measure(folder, views):
    model = geometry.parse_binary_model((folder / MODEL).read_bytes(), readonly=True)
    _, faces, _, colors, labels = materials.assemble(model)
    origin, axes = materials.blink.ear.review.camera(0, views)
    rows = []
    panels = []
    for t in STEPS:
        parts, _ = motion.pose(model, [0, 0, 0, 0, t, t, 0, 0])
        p = np.vstack([points for points, _ in parts]) * 1000
        normals = materials.blink.modeling.calculate_vertex_normals(p, faces)
        _, tint, *_ = materials.render((p, faces, normals, colors, labels), views, 0)
        panels.append(tint[155:235, 90:324])
        projected = p @ axes.T + origin
        areas = []
        for left, lash, eye in zip((210, 100), LASH_PARTS, EYE_PARTS, strict=True):
            frame = projected.copy()
            frame[:, :2] = (frame[:, :2] - [left, 155] + 0.5) * ZOOM - 0.5
            ids, _ = appearance.visible_triangle_samples(frame, faces)
            crop = ids[: 80 * ZOOM, : 100 * ZOOM]
            visible = labels[crop[crop >= 0]]
            areas.append(
                {
                    "lashPx2": float(np.sum(visible == lash) / ZOOM**2),
                    "eyePx2": float(np.sum(visible == eye) / ZOOM**2),
                }
            )
        rows.append({"blink": t, "areas": areas})
    return rows, np.vstack(panels)


def run(root, source, before, after, out):
    views = materials.blink.ear.inputs(root, source)[0]
    first, a = measure(before, views)
    second, b = measure(after, views)
    out.mkdir()
    (out / REPORT).write_text(json.dumps({"before": first, "after": second}, indent=2))
    image = Image.fromarray(np.hstack((a, b)))
    image.resize((image.width * 2, image.height * 2)).save(out / CHART)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "before", "after", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
