"""양쪽 사선의 눈 경계를 좌우 반전해 카메라 배율과 수직 이동을 보정한 뒤 비교한다."""

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scripts import head_liner_fit as liner
from workflow.domains.modeling_studio import eye_opening as eye
from workflow.domains.modeling_studio import face_motion_review

PAIRS = {"near": (2, 5), "far": (3, 4)}
BANDS = ("upperLid", "linerTop", "lowerLid")
REPORT = "paired-eyes.json"
SHEET = "paired-eyes.png"
SAMPLES = np.linspace(0.15, 0.85, 71)
COLORS = ("#ffb853", "#5bdfe8")
MIRROR_SLOT = 7
PRIMARY_SLOT = 1
YAW = "yaw"


def profiles(opening, line, flip, view, scale):
    """가로 위치는 개안 폭의 중앙 70%를 사용한다. 높이와 기울기는 개별 눈에 맞추지 않는다."""
    if flip:
        opening, line = opening[:, ::-1], line[:, ::-1]
    cols = np.flatnonzero(opening.any(0))
    if len(cols) < 2 or view["scale"] <= 0 or view["elevation"] != 0:
        raise ValueError("수평 카메라와 유효한 눈 영역이 필요합니다.")
    x = np.rint(cols[0] + SAMPLES * (cols[-1] - cols[0])).astype(int)
    if not opening[:, x].any(0).all():
        raise ValueError("개안 영역이 분리되어 있습니다.")
    heights = np.stack(
        [
            opening.argmax(0)[x],
            line.argmax(0)[x],
            len(opening) - 1 - opening[::-1].argmax(0)[x],
        ]
    ).astype(float)
    heights[1, ~line[:, x].any(0)] = np.nan
    y = (heights + 0.5) / eye.ZOOM - 0.5 + eye.TOP - eye.head_sheet.SIZE / 2
    return (y - view["offsetY"]) * scale / view["scale"]


def summarize(curves):
    a, b, c, d = curves
    valid = np.isfinite(curves).all(0)
    if valid.sum() < len(valid) * 0.8:
        raise ValueError("좌우 공통 표본이 부족합니다.")
    ref = (b - a)[valid]
    model = (d - c)[valid]
    errors = np.stack([(c - a)[valid], (d - b)[valid]])
    return {
        "samples": int(valid.sum()),
        "referenceGapPx": float(np.median(ref)),
        "projectedGapPx": float(np.median(model)),
        "residualGapPx": float(np.median(ref - model)),
        "pairedMaePx": float(np.abs(errors).mean()),
        "sharedShiftBoundPx": float(np.abs(ref - model).mean() / 2),
    }


def compare(blob, views):
    model = liner.geometry.parse_binary_model(blob, readonly=True)
    posed, _ = face_motion_review.pose(model, np.zeros(8))
    parts = [posed[i] for i in eye.PARTS]
    rows = {}
    plots = []
    for name, indices in PAIRS.items():
        reference = []
        actual = []
        for i in indices:
            slot, _ = eye.CROPS[i]
            args = (slot == MIRROR_SLOT, views[slot], views[0]["scale"])
            labels = eye.visible_parts(parts, i, views)
            reference.append(profiles(eye.reference(i), liner.target(i), *args))
            actual.append(
                profiles(
                    np.isin(labels, eye.PARTS[1:3]),
                    np.isin(labels, liner.LASH_PARTS),
                    *args,
                )
            )
        curves = np.stack(reference + actual)
        rows[name] = {band: summarize(curves[:, k]) for k, band in enumerate(BANDS)}
        plots.append(curves)
    return rows, plots


def evaluate(blob, views):
    """고정 시점 측정과 반대 사선 수평각만 대칭으로 바꾼 대조 실험을 분리한다."""
    fixed, plots = compare(blob, views)
    mirrored = [dict(view) for view in views]
    mirrored[MIRROR_SLOT][YAW] = (360 - views[PRIMARY_SLOT][YAW]) % 360
    control, _ = compare(blob, mirrored)
    return {
        "fixed": fixed,
        "yawControl": control,
        "fixedYaw": [views[i][YAW] for i in (PRIMARY_SLOT, MIRROR_SLOT)],
        "controlYaw": mirrored[MIRROR_SLOT][YAW],
    }, plots


def chart(plots):
    im = Image.new("RGB", (880, 470), "#101d28")
    draw = ImageDraw.Draw(im)
    for j, curves in enumerate(plots):
        for side in range(2):
            x = 440 * side
            y = 235 * j
            draw.text(
                (x + 20, y + 10),
                f"{list(PAIRS)[j]}  /  {('reference', 'mesh')[side]}    gold 1   cyan 7 mirrored",
            )
            for i in range(2):
                for heights in curves[2 * side + i]:
                    pts = [
                        (x + 30 + 5.3 * k, y + 187 + v * 3.6)
                        for k, v in enumerate(heights)
                    ]
                    for a, b in itertools.pairwise(pts):
                        if np.isfinite([a, b]).all():
                            draw.line([a, b], COLORS[i], 2)
    return im


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "camera", "source", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    views = liner.ear.inputs(args.root, args.camera)[0]
    report, plots = evaluate((args.source / liner.MODEL).read_bytes(), views)
    args.out.mkdir()
    (args.out / REPORT).write_text(json.dumps(report, indent=2))
    chart(plots).save(args.out / SHEET)
