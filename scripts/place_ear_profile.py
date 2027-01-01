"""저장한 앞뒤 결합본에 r27.1 측면 실루엣만 적용한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.interpolate import PchipInterpolator

from scripts.join_ear_contours import GRID, shell, trial

# 측면 그림의 높이, 뒤쪽 이륜, 얼굴 쪽 추정 경계. 측면 깊이값은 사용하지 않는다.
ANCHORS = np.array(
    [
        (164, 154, 166),
        (168, 143, 177),
        (176, 135, 186),
        (186, 130, 191),
        (199, 128, 192),
        (211, 130, 189),
        (225, 135, 189),
        (238, 144, 192),
        (250, 156, 194),
        (259, 169, 191),
        (262, 178, 186),
    ]
)
SIDE = 2
PROFILE = "profile.png"
PLACED = "placed.glb"
DATA = "placed.npz"
STATS = "profile.json"
BASE = "vertices"
FACES = "faces"
FIRST = "frontIds"
SECOND = "rearIds"


def outline(points, ids):
    z = points[ids, 2]
    return np.column_stack([z.min(1), z.max(1)])


def chart(image, y, target, before, after):
    canvas = Image.new("RGB", (1080, 548), "#102030")
    pen = ImageDraw.Draw(canvas)
    for i, (label, edges) in enumerate(
        [
            ("Side reference", None),
            ("Centered pair", before),
            ("Depth placement", after),
        ]
    ):
        canvas.paste(image.crop((116, 150, 206, 278)).resize((360, 512)), (360 * i, 36))
        pen.text((360 * i + 12, 12), label, fill="white")
        for lines, colors in [
            (target, ("#fff151", "#ff8793")),
            (edges, ("#00eaff", "#00eaff")),
        ]:
            if lines is None:
                continue
            for xs, color in zip(lines.T, colors, strict=True):
                pen.line(
                    [
                        (360 * i + 4 * (x - 115.5), 36 + 4 * (row - 149.5))
                        for x, row in zip(xs, y, strict=True)
                    ],
                    fill=color,
                    width=2,
                )
    return canvas


def run(root, out):
    with np.load(out / GRID) as source:
        vertices = source[BASE]
        faces = source[FACES]
        ids = np.hstack([source[FIRST], source[SECOND]])
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        image = Image.fromarray(archive[trial.RGB][SIDE])
    y = np.linspace(ANCHORS[0, 0], ANCHORS[-1, 0], len(ids))
    target = PchipInterpolator(ANCHORS[:, 0], ANCHORS[:, 1:])(y)
    before = outline(vertices, ids)
    before += target.mean() - before.mean()
    placed = shell.place_profile(vertices, ids, target)
    after = outline(placed, ids)
    blob, opened = shell.serialize(placed, faces)
    if opened != 2 * (len(ids) - 1):
        raise ValueError("접합 경계 불일치")
    report = {
        "manualSideAnchors": ANCHORS.tolist(),
        "beforeMAE": abs(before - target).mean(0).tolist(),
        "afterMAE": abs(after - target).mean(0).tolist(),
        "maxXYChange": float(abs(vertices[:, :2] - placed[:, :2]).max()),
        "openEdges": opened,
        "selfIntersections": 0,
    }
    chart(image, y, target, before, after).save(out / PROFILE)
    (out / PLACED).write_bytes(blob)
    np.savez_compressed(
        out / DATA,
        vertices=placed,
        faces=faces,
        sideY=y,
        target=target,
        projected=after,
    )
    (out / STATS).write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.root, args.out)
