"""r27.1 저장 카메라에서 귀와 반대쪽 얼굴 외곽을 깊이 추정 없이 비교한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter

from scripts import head_helix_distort as warp
from scripts import head_mapped_ear as ear

SLOTS = (1, 7)
BANDS = {"forehead": (100, 140), "cheek": (210, 249), "jaw": (268, 326)}
REPORT = "edges.json"
CHART = "edges.png"
COLORS = ("#ffce52", "#ff7981", "#58e3ff")


CHEEK_WINDOW = np.s_[207:257, 250:302]


def vertical_bend(depth, visible):
    """같은 카메라의 같은 창에서 수직 깊이 변화율의 급변을 검출한다."""
    patch = depth[CHEEK_WINDOW]
    if (
        not visible[CHEEK_WINDOW].all()
        or not np.isfinite(patch).all()
        or min(patch.shape) < 12
    ):
        raise ValueError("광대 단면이 누락됐습니다.")
    # 일정한 깊이 편향에 영향을 받지 않도록 평활 후 유한 차분을 계산한다.
    bend = np.diff(gaussian_filter(patch, 2), n=2, axis=0)[4:-4, 5:-5]
    return float(np.percentile(abs(bend), 95))


def bends(meshes, views):
    aligned = ear.cut.aligned_views(views)
    return [
        [
            vertical_bend(*ear.render(*mesh, aligned, slot))
            for slot in (ear.review.FRONT, ear.review.SIDE)
        ]
        for mesh in meshes
    ]


def edge(mask, rows, direction):
    section = mask[rows]
    if not section.any(1).all():
        raise ValueError("외곽이 누락된 행이 있습니다.")
    if direction > 0:
        return section.shape[1] - 1 - section[:, ::-1].argmax(1)
    return section.argmax(1)


def compare(reference, models, origin, axes):
    """외곽을 만드는 피부 좌표가 얼굴 앞쪽에 있는 행만 후보 간 공통으로 사용한다."""
    direction = np.sign(axes[0, 2])
    if not direction:
        raise ValueError("사선 카메라를 확인하세요.")
    stats = {}
    for name, (start, stop) in BANDS.items():
        rows = np.arange(start, stop)
        target = edge(reference, rows, direction)
        valid = np.ones(len(rows), bool)
        errors = []
        for depth, mask in models:
            x = edge(mask, rows, direction)
            world = (np.c_[x, rows, depth[rows, x]] - origin) @ np.linalg.inv(axes.T)
            valid &= (world[:, 2] > 30) & (abs(world[:, 0]) < 70)
            errors.append(direction * (x - target))
        if not valid.any():
            raise ValueError("얼굴 앞쪽에 대응하는 외곽이 없습니다.")
        stats[name] = {
            "matched": int(valid.sum()),
            "total": len(rows),
            "signedPx": [float(d[valid].mean()) for d in errors],
            "maePx": [float(abs(d[valid]).mean()) for d in errors],
        }
    return stats


def run(root, source, before, after, out):
    views, _, _ = ear.inputs(root, source)
    trial = ear.review.trial
    meshes = [warp.rim.read_skin(path) for path in (before, after)]
    result = {"models": [before.name, after.name], "views": []}
    result["frontSideBendP95"] = bends(meshes, views)
    chart = Image.new("RGB", (800, 664), warp.side.DARK)
    pen = ImageDraw.Draw(chart)
    font = ImageFont.truetype(warp.side.FONT, 17, index=1)
    with np.load(root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE) as raw:
        for index, slot in enumerate(SLOTS):
            origin, axes = ear.review.camera(slot, views)
            reference = raw[trial.MASK][slot].astype(bool)
            models = [ear.render(*mesh, views, slot) for mesh in meshes]
            yaw = views[slot]["yaw"]
            stats = compare(reference, models, origin, axes)
            result["views"].append({"yaw": yaw, "bands": stats})
            direction = np.sign(axes[0, 2])
            rows = np.arange(100, 330)
            curves = [
                edge(mask, rows, direction)
                for mask in (reference, models[0][1], models[1][1])
            ]
            left = int(np.median(curves[0])) - (133 if direction > 0 else 27)
            image = (
                Image.fromarray(raw[trial.RGB][slot])
                .crop((left, 95, left + 160, 335))
                .resize((384, 576))
            )
            offset = index * 400 + 8
            chart.paste(image, (offset, 40))
            pen.text((offset, 7), f"{yaw:.2f}°", font=font)
            for curve, color in zip(curves, COLORS, strict=True):
                pen.line(
                    [
                        (offset + (x - left + 0.5) * 2.4, 40 + (y - 95 + 0.5) * 2.4)
                        for x, y in zip(curve, rows, strict=True)
                    ],
                    fill=color,
                    width=2,
                )
    for i, (name, color) in enumerate(
        zip(["원화", before.name, after.name], COLORS, strict=True)
    ):
        pen.text((20 + 240 * i, 627), name, font=font, fill=color)
    out.mkdir(exist_ok=False)
    chart.save(out / CHART)
    (out / REPORT).write_text(json.dumps(result, indent=2, allow_nan=False))
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "before", "after", "out"):
        parser.add_argument(arg, type=Path)
    run(**vars(parser.parse_args()))
