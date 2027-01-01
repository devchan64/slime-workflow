"""귀 앞뒤의 대응 좌표와 변형된 후면 깊이를 출력한다. 원화와 모델은 변경하지 않는다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scripts.map_ear_pairs import (
    BAND,
    INSET,
    INTERVAL,
    REPORT,
    camera,
    frame,
    paired_mesh,
    reproject,
    work,
)
from workflow.domains.modeling_studio import contour_warp as warp
from workflow.domains.modeling_studio import ear_warp_review as review
from workflow.domains.modeling_studio import trial_review as trial

GRID = "ear-warp.npz"
SHEET = "ear-warp.png"
SCALE = 4


def diagram(rgb, front, grid, fields, views):
    canvas = Image.new("RGB", (1280, 536), "#102231")
    pen = ImageDraw.Draw(canvas)
    for i, label in enumerate(
        ("Front", "Rear mirrored", "Before / after", "Front / warped rear")
    ):
        pen.text((10 + i * 320, 5), label, fill="white")
    for i, tile in enumerate((rgb[0], rgb[4, :, ::-1])):
        canvas.paste(
            Image.fromarray(tile[158:286, 45:125]).resize((320, 512)), (i * 320, 24)
        )

    def point(x, y, i):
        return (i * 320 + (x - 45) * SCALE + 2, 24 + (y - 158) * SCALE + 2)

    rear = grid[:, 0].copy()
    rear[:, 0] = rgb.shape[2] - 1 - rear[:, 0]
    for i, (line, color) in enumerate(((front, "cyan"), (rear, "#ff9ce0"))):
        pen.line([point(x, y, i) for x, y in line], fill=color, width=2)
        for x, y in line[::8]:
            u, v = point(x, y, i)
            pen.ellipse((u - 3, v - 3, u + 3, v + 3), fill=color)
    before = reproject(
        np.column_stack([grid[:, 0], np.zeros(len(grid))]),
        camera(4, views),
        camera(0, views),
    )
    pen.line([point(x, y, 2) for x, y, _ in before], fill="#ff9ce0", width=2)
    pen.line([point(x, y, 2) for x, y in front], fill="cyan", width=2)
    for j, (x, y) in enumerate(front):
        if j % 6 == 0:
            pen.line([point(*before[j, :2], 2), point(x, y, 2)], fill="white")
        for i, values in enumerate(fields):
            line = values[j]
            for k in range(INSET, len(line)):
                if not np.isfinite(line[k - 1 : k + 1]).all():
                    continue
                u, v = point(x + k, y, 3)
                color = ("#43f8fd", "#ff95cd")[i]
                if line[k] // INTERVAL != line[k - 1] // INTERVAL:
                    pen.rectangle((u + i * 2, v, u + i * 2 + 1, v + 3), fill=color)
        u, v = point(x, y, 3)
        pen.line((u, v, u, v + 3), fill="white")
    return canvas


def run(root, key, out):
    data = root / trial.INPUTS
    views = json.loads((data / trial.VIEWS).read_text())
    blob = work.read_asset(root, work.entries(root)[key], work.MODEL)
    mesh = paired_mesh(blob)
    with np.load(data / trial.DEPTH / trial.head_sheet.ARCHIVE) as archive:
        masks = archive[trial.MASK].astype(bool)
        depth = archive[trial.DEPTH]
        rgb = archive[trial.RGB]
    stats, front, grid, _ = review.calculate(masks, depth, views, review.SEARCH, BAND)
    fields = []
    for slot in (0, 4):
        _, ear, ref, _ = frame(mesh, slot, views, depth[slot], masks[slot])
        field = np.where(ear, ref, np.nan)
        if slot == 4:
            values = warp.sample_depth(field, grid)
        else:
            x, y = front.astype(int).T
            values = field[y[:, None], x[:, None] + np.arange(BAND + 1)]
        fields.append(values)
    valid = np.isfinite(fields).all(axis=0)
    stats["commonInteriorRows"] = int(valid[:, INSET:].all(axis=1).sum())
    canvas = diagram(rgb, front, grid, fields, views)
    out.mkdir(exist_ok=False)
    canvas.save(out / SHEET)
    np.savez_compressed(
        out / GRID,
        frontXY=front,
        rearXY=grid,
        frontDepthMm=fields[0],
        rearDepthMm=fields[1],
        common=valid,
    )
    (out / REPORT).write_text(json.dumps(stats, indent=2, allow_nan=False))
    print(stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("key")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.root, args.key, args.out)
