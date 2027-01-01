"""r27.1 사선 표시로 측면 귀의 재투영을 추정하고 고정 카메라와 비교한다."""

import argparse
import hashlib
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.interpolate import CubicSpline
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    depth_contours as dc,
    ear_placement,
    head_sheet,
    outline_distance,
    replay_concha,
    replay_ear_join,
    trial_review as trial,
    work_review,
)

SLOTS = (1, 2, 3, 5, 6, 7)
FIT = (1, 3, 5, 7)
SIDES = (2, 6)
YAW = "yaw"
REPORT = "yaw.json"
SHEET = "yaw.png"
DEPTH_HASH = "4ee94f229da679e41e077e7664e34816e57bd94d9976b0ee274201385dc12f06"
# 원화별 100×120 창 중앙과 좌우 정규화 부호. 3·5는 가림에 주의한다.
WINDOWS = {
    1: (-1, 86, 321),
    2: (-1, 168, 322),
    3: (-1, 264, 321),
    5: (1, 139, 324),
    6: (1, 239, 322),
    7: (1, 319, 322),
}
MARKS = dict(
    tragus=[(20, 65), (38, 59), (30, 65), (29, 66), (45, 62), (26, 64)],
    lobule=[(10, 109), (38, 104), (40, 107), (37, 109), (44, 105), (19, 109)],
    helix=[(41, 12), (57, 4), (32, 4), (25, 7), (64, 5), (47, 10)],
)
# r27.28에서 추정한 외곽선. 위 기준점과는 별도 측정한다.
LINES = {
    2: [
        (22, 35),
        (29, 17),
        (45, 8),
        (65, 7),
        (81, 15),
        (89, 34),
        (87, 56),
        (74, 80),
        (48, 101),
        (33, 104),
        (24, 99),
        (27, 78),
        (34, 62),
        (28, 46),
    ],
    6: [
        (30, 35),
        (38, 17),
        (55, 6),
        (75, 7),
        (90, 17),
        (97, 36),
        (93, 56),
        (79, 82),
        (55, 102),
        (41, 105),
        (30, 98),
        (35, 79),
        (42, 62),
        (36, 46),
    ],
}
EAR = "earPx"
EYE = "eyeRgb"
LIP = "lipRgb"
NOSE = "nosePx"
IOU = "iou"
ANCHORS = "anchorRmsPx"
NOSE_TOLERANCE_PX = 0.5
IOU_TOLERANCE = 0.001
RANGE = range(17)


def camera(slot, view):
    sign, cx, cy = WINDOWS[slot]
    sample = np.vstack((np.zeros(3), np.eye(3))) * [sign, 1, 1] * 0.001
    uv = (dc.project(sample, slot, view)[:, :2] - [cx, cy]) * [sign, 1] + [
        50 if sign > 0 else 49,
        60,
    ]
    return np.column_stack([(uv[1:] - uv[0]).T, uv[0]])


def reference_line(slot):
    points = np.array(LINES[slot] + LINES[slot][:1])
    arc = np.r_[0, np.linalg.norm(np.diff(points, axis=0), axis=1).cumsum()]
    return CubicSpline(arc, points, bc_type="periodic")(np.linspace(0, arc[-1], 400))


def select(rows):
    """고정 시점보다 눈·입 색 오차가 커지지 않는 후보 안에서 귀 윤곽을 비교한다."""
    first = rows[0]
    allowed = [
        i
        for i, r in enumerate(rows)
        if r[EYE] <= first[EYE]
        and r[LIP] <= first[LIP]
        and r[NOSE] <= first[NOSE] + NOSE_TOLERANCE_PX
        and r[IOU] >= first[IOU] - IOU_TOLERANCE
    ]
    return min(allowed, key=lambda i: rows[i][EAR])


def evaluate(mesh, region, slot, view, anchors, rgb, reference):
    points, faces, colors = mesh
    sign, cx, cy = WINDOWS[slot]
    _, mask, t, w = dc.rasterize(points, faces, slot, view)
    img = np.full((*mask.shape, 3), 255, np.uint8)
    img[mask] = (colors[t] * w[:, :, None]).sum(1).clip(0, 255)
    start = (len(mask) - head_sheet.SIZE) // 2
    visible = mask[start : start + head_sheet.SIZE]
    color = img[start : start + head_sheet.SIZE]
    difference = np.abs(color.astype(float) - rgb)[:, ::-sign]

    def edge(binary):
        lines = binary[220:264, ::sign]
        if not lines.any(axis=1).all():
            raise ValueError("코 윤곽의 유효 행이 부족합니다.")
        return lines.argmax(1)

    buf = np.full(mask.shape, -1, int)
    buf[mask] = region[t].all(1).astype(int)
    # 카메라 변경으로 귀가 원화 창을 넘어도 자르지 않는다.
    window = buf[cy - 90 : cy + 90, cx - 90 : cx + 90][:, ::sign]
    curve = outline_distance.visible_outline(window, np.array([False, True])) - [40, 30]
    projected = camera(slot, view)
    residual = [
        projected @ np.r_[item["pointMm"], 1] - MARKS[name][SLOTS.index(slot)]
        for name, item in anchors.items()
    ]
    return dict(
        yaw=view[YAW],
        anchorRmsPx=float(np.sqrt(np.mean(np.sum(np.square(residual), axis=1)))),
        earPx=outline_distance.compare_outlines(reference_line(slot), curve)["meanPx"],
        eyeRgb=float(difference[170:216, 255:339].mean()),
        lipRgb=float(difference[266:305, 290:355].mean()),
        nosePx=float(abs(edge(visible) - edge(reference)).mean()),
        iou=float((visible & reference).sum() / (visible | reference).sum()),
    ), color


def run(root, key, output, register=False):
    item = work_review.entries(root)[key]
    views = fixed_views(root, item)
    blob = work_review.read_asset(root, item, work_review.MODEL)
    archive = root / trial.INPUTS / trial.DEPTH / head_sheet.ARCHIVE
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DEPTH_HASH:
        raise ValueError("r27.1 원화 마스크를 확인하세요.")
    with np.load(archive) as data:
        rgb = data[trial.RGB]
        masks = data[trial.MASK].astype(bool)
    mesh = trial.assembled(blob)
    ears = replay_ear_join.paired_rings(mesh[0])
    matrices = {i: camera(i, views[i]) for i in SLOTS}
    anchors = {
        name: ear_placement.landmark_consistency(
            matrices, dict(zip(SLOTS, marks, strict=True)), FIT
        )
        for name, marks in MARKS.items()
    }
    report = dict(
        sourceHash=hashlib.sha256(blob).hexdigest(),
        anchors=anchors,
        observations=MARKS,
        slots=SLOTS,
        views=[],
    )
    sheet = Image.new("RGB", (4 * head_sheet.SIZE, 480), "#152433")
    draw = ImageDraw.Draw(sheet)
    for row, i in enumerate(SIDES):
        sign = WINDOWS[i][0]
        region = np.zeros(len(mesh[0]), bool)
        region[ears[int(sign > 0)][20 * replay_concha.RING_SIZE :]] = True
        rows = []
        images = []
        for angle in RANGE:
            view = dict(views[i], yaw=views[i][YAW] + sign * angle)
            metrics, image = evaluate(mesh, region, i, view, anchors, rgb[i], masks[i])
            rows.append(metrics)
            images.append(image)
        choice = select(rows)
        best = min(RANGE, key=lambda j: rows[j][EAR])
        report["views"].append(dict(slot=i, selected=choice, earOnly=best, sweep=rows))
        for col, (title, n) in enumerate(
            [("Reference", None), ("Fixed", 0), ("Joint", choice), ("Ear only", best)]
        ):
            x = col * head_sheet.SIZE
            y = row * 240
            tile = rgb[i] if n is None else images[n]
            if n is not None:
                r = rows[n]
                title += (
                    f"  {r[YAW]:.1f} deg    ear {r[EAR]:.2f}px    nose {r[NOSE]:.2f}px"
                )
            draw.text((x + 10, y + 6), title, fill="white")
            sheet.paste(Image.fromarray(tile[115:325]), (x, y + 26))
    if register:
        output = output.resolve()
        candidate = output / SHEET
        if not candidate.is_relative_to(root) or not work_review.ALLOWED.fullmatch(
            str(candidate.relative_to(root))
        ):
            raise ValueError("프로젝트 내부 검수 폴더를 지정하세요.")
        png = io.BytesIO()
        sheet.save(png, format="PNG")
        item[work_review.YAW_COMPARISON] = trial.store_file(
            root, candidate, png.getvalue()
        )
        trial.store_file(
            root,
            output / REPORT,
            json.dumps(report, indent=2, allow_nan=False).encode(),
        )
        work_review.register(root, {key: item})
        return
    output.mkdir(parents=True, exist_ok=False)
    sheet.save(output / SHEET)
    (output / REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("review_id")
    parser.add_argument("output", type=Path)
    parser.add_argument("--register", action="store_true")
    args = parser.parse_args()
    run(args.project.resolve(), args.review_id, args.output, args.register)
