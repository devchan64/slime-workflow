"""r27.1 수기 눈 윤곽과 두 검수본에서 실제 노출된 구형 안구를 대조한다."""

import argparse
import json
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageDraw
import io
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    geometry,
    head_sheet,
    work_review,
    trial_review,
    face_motion_review,
)

from workflow.domains.modeling_studio.eye_opening import (
    inner_corner_iou,
    PARTS,
    ZOOM,
    WIDTH,
    HEIGHT,
    TOP,
    CROPS,
    MARKS as MARKS,
    reference,
    exposure,
    score,
)

from workflow.domains.modeling_studio.eye_regressions import (
    CORNER_IOU,
    regressions,
    measure_skin,
)

BROW_REPORT = "eye-regressions.json"
CORNER_REPORT = "inner-corners.json"
SHEET = "eye-opening.png"
REPORT = "eye-opening.json"


def read_parts(root, item):
    blob = work_review.read_asset(root, item, work_review.MODEL)
    model = geometry.parse_binary_model(blob, readonly=True)
    parts, _ = face_motion_review.pose(model, np.zeros(8))
    return [parts[i] for i in PARTS]


def render(root, base, item):
    views = fixed_views(root, item)
    if views != fixed_views(root, base):
        raise ValueError("같은 카메라가 필요합니다.")
    models = [read_parts(root, entry) for entry in (base, item)]
    image = Image.open(
        io.BytesIO(work_review.read_asset(root, item, work_review.COMPARISON))
    ).convert("RGB")
    rows = []
    tiles = []
    for i, (slot, x) in enumerate(CROPS):
        left = x - WIDTH // 2
        top = slot * head_sheet.SIZE + TOP
        crop = image.crop((left, top, left + WIDTH, top + HEIGHT)).resize(
            (WIDTH * ZOOM, HEIGHT * ZOOM)
        )
        target = reference(i)
        scores = []
        corners = []
        line = []
        for title, mask in zip(
            ("Reference", "Before", "After"),
            [target] + [exposure(parts, i, views) for parts in models],
            strict=True,
        ):
            metrics = score(mask, target)
            scores.append(metrics)
            corners.append(inner_corner_iou(mask, target, i))
            tile = np.array(crop)
            for area, color in ((target, (0, 255, 220)), (mask, (255, 110, 32))):
                if area is target and color[0]:
                    continue
                curves = cv2.findContours(
                    area.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
                )[0]
                cv2.drawContours(tile, curves, -1, color, 2)
            panel = Image.new("RGB", (WIDTH * ZOOM, HEIGHT * ZOOM + 24), "#122536")
            panel.paste(Image.fromarray(tile), (0, 24))
            ImageDraw.Draw(panel).text(
                (4, 4),
                f"{title}   view {slot}   width {metrics['widthPx']:.2f}px   IoU {metrics['iou']:.3f}",
            )
            line.append(np.array(panel))
        rows.append(
            dict(
                slot=slot,
                centerX=x,
                cornerIoU=corners[1:],
                reference=scores[0],
                before=scores[1],
                after=scores[2],
                noLashes=[
                    score(exposure(parts[:3], i, views), target) for parts in models
                ],
            )
        )
        tiles.append(np.hstack(line))
    stream = io.BytesIO()
    Image.fromarray(np.vstack(tiles)).save(stream, format="PNG")
    return stream.getvalue(), rows


def brow_review(root, base, item, rows, corners):
    """동일한 위상과 고정 시점에서 피부 공통 영역과 눈꺼풀 경계 포함 영역을 별도로 검사한다."""
    before, faces = read_parts(root, base)[0]
    after, other = read_parts(root, item)[0]
    measurements = measure_skin(
        (before, faces),
        (after, other),
        fixed_views(root, item),
        root / trial_review.INPUTS,
    )
    return json.dumps(
        dict(
            baseline=base[work_review.MODEL],
            candidate=item[work_review.MODEL],
            measurements=measurements,
            regressions=regressions(rows, corners, measurements),
        ),
        allow_nan=False,
        indent=2,
    ).encode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    parser.add_argument("output", type=Path)
    parser.add_argument("--register", action="store_true")
    parser.add_argument(
        "--brow-review",
        action="store_true",
        help="동일 위상의 눈두덩과 눈구석 퇴행 기록",
    )
    args = parser.parse_args()
    root = args.root.resolve()
    entries = work_review.entries(root)
    base, item = entries[args.baseline], entries[args.candidate]
    png, rows = render(root, base, item)
    corner_rows = [row.pop(CORNER_IOU) for row in rows]
    corner_data = json.dumps(
        dict(baseline=args.baseline, candidate=args.candidate, beforeAfter=corner_rows),
        indent=2,
    ).encode()
    report = dict(
        baseline=base[work_review.MODEL],
        candidate=item[work_review.MODEL],
        measurements=rows,
    )
    data = json.dumps(report, indent=2, allow_nan=False).encode()
    brow = (
        brow_review(root, base, item, rows, corner_rows) if args.brow_review else None
    )
    path = args.output.resolve()
    if args.register:
        if not path.is_relative_to(root) or not work_review.ALLOWED.fullmatch(
            str((path / SHEET).relative_to(root))
        ):
            raise ValueError("검수 폴더를 확인하세요.")
        item[work_review.EYE_OPENING] = trial_review.store_file(root, path / SHEET, png)
        trial_review.store_file(root, path / REPORT, data)
        trial_review.store_file(root, path / CORNER_REPORT, corner_data)
        if brow is not None:
            trial_review.store_file(root, path / BROW_REPORT, brow)
        work_review.register(root, {args.candidate: item})
    else:
        path.mkdir(parents=True, exist_ok=False)
        (path / SHEET).write_bytes(png)
        (path / REPORT).write_bytes(data)
        (path / CORNER_REPORT).write_bytes(corner_data)
        if brow is not None:
            (path / BROW_REPORT).write_bytes(brow)


if __name__ == "__main__":
    main()
