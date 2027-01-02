"""원화 눈 개방 영역의 코 쪽 20%를 좌우와 시점별로 비교한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scripts.head_lid_seal import MODEL, face_motion_review
from scripts.head_reference_eyes import ear, eye, geometry

SHEET = "inner-corners.png"
REPORT = "inner-corners.json"
METRICS = ("iou", "cornerIoU")
BACKGROUND = (16, 25, 39)
MATCH = (202, 216, 221)
MISSING = (255, 162, 57)
EXTRA = (26, 204, 218)
GUIDE = (244, 92, 133)
WIDTH = 138
HEIGHT = 190

UNREACHABLE = (210, 68, 114)


def cell(actual, target, index, globe):
    """모든 시점에서 눈 안쪽 끝이 화면 오른쪽이 되도록 표시만 반전한다."""
    if index % 2:
        actual, target = actual[:, ::-1], target[:, ::-1]
        globe = globe[:, ::-1]
    cols = np.flatnonzero(target.any(0))
    boundary = cols[-1] - 0.2 * np.ptp(cols)
    y = int(np.where(target)[0].mean())
    start = int(boundary) - WIDTH // 2
    grid = np.empty((*actual.shape, 3), np.uint8)
    grid[:] = BACKGROUND
    grid[actual & target] = MATCH
    grid[target & ~actual] = MISSING
    grid[target & ~globe] = UNREACHABLE
    grid[actual & ~target] = EXTRA
    grid[::3, int(np.ceil(boundary))] = GUIDE
    return Image.fromarray(grid).crop(
        (start, y - HEIGHT // 2, start + WIDTH, y + HEIGHT // 2)
    )


def losses(labels, target, globe, index):
    """불일치 표본을 안구 투영 한계, 피부 가림, 속눈썹 가림, 과다 노출로 분리한다."""
    area = eye.inner_corner_area(target, index)
    actual = np.isin(labels, eye.PARTS[1:3])
    missing = target & area & globe & ~actual
    if np.any(actual & ~globe) or np.any(missing & (labels < 0)):
        raise ValueError("가시 영역과 안구 투영이 일치하지 않습니다.")
    return {
        "matched": int((area & target & actual).sum()),
        "outsideGlobe": int((area & target & ~globe).sum()),
        "skin": int((missing & (labels == eye.PARTS[0])).sum()),
        "lashes": int((missing & np.isin(labels, eye.PARTS[3:])).sum()),
        "excess": int((area & ~target & actual).sum()),
    }


def changes(reference, candidate):
    """첫 모델 대비 양쪽 눈의 변화량을 %p로 기록한다. 누락된 눈은 통과시키지 않는다."""
    rows = []
    for (slot, x), before, after in zip(eye.CROPS, reference, candidate, strict=True):
        for sample in (before, after):
            if (sample["slot"], sample["centerX"]) != (slot, x):
                raise ValueError("원화 시점과 눈 위치가 일치하지 않습니다.")
            if not all(0 <= sample[key] <= 1 for key in METRICS):
                raise ValueError("눈 일치율이 유효하지 않습니다.")
        delta = {key: 100 * (after[key] - before[key]) for key in METRICS}
        rows.append(
            {
                "slot": slot,
                "centerX": x,
                "deltaPp": delta,
                "regressed": [key for key in METRICS if delta[key] < 0],
            }
        )
    return rows


def compare(root, source, folders, out):
    views = ear.inputs(root, source)[0]
    sheet = Image.new(
        "RGB", (len(eye.CROPS) * (WIDTH + 4), len(folders) * (HEIGHT + 30)), BACKGROUND
    )
    draw = ImageDraw.Draw(sheet)
    records = []
    for row, folder in enumerate(folders):
        blob = (folder / MODEL).read_bytes()
        model = geometry.parse_binary_model(blob, readonly=True)
        posed, _ = face_motion_review.pose(model, np.zeros(8))
        parts = [posed[i] for i in eye.PARTS]
        metrics = []
        eyes_only = [(parts[0][0][:0], parts[0][1][:0]), *parts[1:3]]
        for i, (slot, x) in enumerate(eye.CROPS):
            target = eye.reference(i)
            labels = eye.visible_parts(parts, i, views)
            actual = np.isin(labels, eye.PARTS[1:3])
            globe = eye.exposure(eyes_only, i, views)
            ceiling = eye.inner_corner_iou(globe & target, target, i)
            corner = eye.inner_corner_iou(actual, target, i)
            metrics.append(
                {
                    "slot": slot,
                    "centerX": x,
                    "globeLimit": ceiling,
                    "samples": losses(labels, target, globe, i),
                    "cornerIoU": corner,
                    "iou": eye.score(actual, target)["iou"],
                }
            )
            left = i * (WIDTH + 4)
            top = row * (HEIGHT + 30)
            draw.text((left + 2, top + 6), f"{slot}/{x}   {corner:.2%}", fill=MATCH)
            sheet.paste(cell(actual, target, i, globe), (left, top + 26))
        record = {"source": folder.name, "eyes": metrics}
        if row:
            comparison = changes(records[0]["eyes"], metrics)
            record["against"] = records[0]["source"]
            record["changes"] = comparison
            for i, item in enumerate(comparison):
                if item["regressed"]:
                    left = i * (WIDTH + 4)
                    draw.rectangle(
                        (left, top, left + WIDTH - 1, top + 23), outline=GUIDE, width=2
                    )
        records.append(record)
    sheet.save(out / SHEET)
    (out / REPORT).write_text(json.dumps(records, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("folders", type=Path, nargs="+")
    compare(**vars(parser.parse_args()))
