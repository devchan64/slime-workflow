"""정면과 후면 두 장에서만 귀의 등고선을 추출하고 외곽을 병합한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from workflow.domains.modeling_studio import contour_warp as warp
from workflow.domains.modeling_studio import paired_shell as shell
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio.ear_warp_review import SEARCH

# r27.1에서 볼 쪽 표본이 섞이지 않게 정한 수동 안쪽 한계. 반전 후 좌표다.
ROOTS = (
    ((171, 84), (175, 91), (195, 94), (220, 100), (248, 106), (264, 110), (268, 104)),
    ((173, 77), (178, 83), (200, 87), (225, 94), (250, 103), (271, 107), (276, 102)),
)
SLOTS = (0, 4)
GRID = "paired-fields.npz"
MODEL = "joined.glb"
SHEET = "contours.png"
COLORS = ("#37ebdc", "#ffabdb")
WIDTH = 33


def sample_pair(masks, depth):
    lines = [warp.exposed_outline(mask, *SEARCH) for mask in masks]
    native = [lines[0], warp.correspondence(*lines)]
    grids = []
    values = []
    for line, mask, field, anchors in zip(native, masks, depth, ROOTS, strict=True):
        x, y = line.T
        right = np.interp(y, *np.array(anchors).T)
        if np.any(right <= x):
            raise ValueError("안쪽 경계를 확인하세요.")
        grid = np.stack(
            [
                np.linspace(x, right, WIDTH, axis=1),
                np.broadcast_to(y[:, None], (len(y), WIDTH)),
            ],
            axis=2,
        )
        grids.append(grid)
        valid = mask.astype(bool) & np.isfinite(field)
        weights = warp.sample_depth(valid.astype(float), grid)
        total = warp.sample_depth(np.where(valid, field, 0), grid)
        values.append(
            np.divide(
                total, weights, out=np.full_like(total, np.nan), where=weights > 0.01
            )
        )
    return grids, values


def draw(rgb, grids, values, vertices, first, second):
    canvas = Image.new("RGB", (1080, 610), "#102030")
    pen = ImageDraw.Draw(canvas)
    for i, (image, grid, z) in enumerate(zip(rgb, grids, values, strict=True)):
        canvas.paste(
            Image.fromarray(image[158:286, 45:125]).resize((360, 576)), (360 * i, 30)
        )

        def screen(x, y, i=i):
            return (360 * i + 4.5 * (x - 44.5), 30 + 4.5 * (y - 157.5))

        pen.line([screen(x, y) for x, y in grid[:, 0]], fill="#fff151", width=3)
        pen.line([screen(x, y) for x, y in grid[:, -1]], fill="#e34749", width=2)
        for segment in shell.contour_segments(grid, z):
            pen.line([screen(*point) for point in segment], fill=COLORS[i], width=2)
        for edge in (grid[0], grid[-1], grid[:, 0]):
            pen.line([screen(*point) for point in edge], fill="#fff151", width=3)
    for j, row in enumerate((12, 32, 53, 74, 88)):
        for i, ids in enumerate((first, second)):
            line = vertices[ids[row]]
            path = [
                (765 + (x - line[0, 0]) * 8, 92 + j * 112 - z * 6) for x, _, z in line
            ]
            pen.line(path, fill=COLORS[i], width=3)
            x, y = path[0]
            pen.ellipse((x - 4, y - 4, x + 4, y + 4), fill="#fff151")
        pen.text((730, 50 + j * 112), f"y={int(line[0, 1])}", fill="white")
    for x, name in [
        (10, "Front"),
        (370, "Rear mirrored"),
        (730, "Joined sections / provisional depth"),
    ]:
        pen.text((x, 9), name, fill="white")
    return canvas


def run(root, out, span):
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:

        def pair(key):
            array = archive[key]
            return array[0], array[4, :, ::-1]

        grids, fields = sample_pair(pair(trial.MASK), pair(trial.DEPTH))
        rgb = pair(trial.RGB)
    vertices, faces, first, second = shell.join(grids[0], *fields, span)
    blob, opened = shell.serialize(vertices, faces)
    if opened != 2 * (len(first) - 1):
        raise ValueError("뿌리 외에 열린 경계가 있습니다.")
    chart = draw(rgb, grids, fields, vertices, first, second)
    report = {
        "slots": SLOTS,
        "provisionalSpanPx": span,
        "sharedVertices": int(np.sum(first == second)),
        "openEdges": opened,
        "faces": len(faces),
        "selfIntersections": 0,
        "headMerged": False,
    }
    out.mkdir(exist_ok=False)
    chart.save(out / SHEET)
    (out / MODEL).write_bytes(blob)
    np.savez_compressed(
        out / GRID,
        frontXY=grids[0],
        mirroredRearXY=grids[1],
        front=fields[0],
        rear=fields[1],
        vertices=vertices,
        faces=faces,
        frontIds=first,
        rearIds=second,
    )
    (out / trial.REPORT).write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--span", type=float, default=8.0)
    args = parser.parse_args()
    run(args.root, args.out, args.span)
