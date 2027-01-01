"""r27.1 고정 카메라에서 외곽과 실제 측면 깊이 단면을 비교한다."""

import io
import argparse
import json
from pathlib import Path
import hashlib
import numpy as np
from PIL import Image
from scripts.ear_cross_section import posterior_sections
from scripts.benchmark_fresh_ear import DEPTH_HASH, render
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    appearance,
    depth_contours,
    geometry,
    head_sheet,
    surface,
    trial_review as trial,
    work_review as review,
    ear_landmarks,
)

ONE_SIDE_FLAG = "--one-side"
ONE_SIDE_SLOTS = (1, 2, 3)
MATCH_ORDER = (0, 2, 1, 3)
FRONT_CENTER = 88
FRONT_ROWS = slice(165, 263)


# r27.1 측면 원화에서 육안으로 표시한 이륜 후연. 귀 확대 컷 기준 (행, 열)이다.
SIDE_POSTERIOR = (
    (50, 35),
    (56, 30),
    (62, 27),
    (68, 25),
    (76, 24),
    (84, 25),
    (92, 26),
    (100, 29),
    (106, 31),
    (114, 36),
)
SIDE_SLOT = 2
CROP_TOP = 123
CROP_HALF = 68
LATERAL_LIMIT_MM = 80


HALF_SPANS = (8, 16)


def posterior_indent(boundary, first_row, half_span):
    """현의 중점보다 화면 오른쪽으로 들어간 거리를 잰다. 가림을 가로질러 보간하지 않는다."""
    windows = np.lib.stride_tricks.sliding_window_view(boundary, 2 * half_span + 1)
    valid = np.flatnonzero(np.isfinite(windows).all(axis=1))
    if not len(valid):
        return {"halfSpan": half_span, "count": 0, "maxInsetPx": None, "row": None}
    spans = windows[valid]
    inset = spans[:, half_span] - (spans[:, 0] + spans[:, -1]) / 2
    peak = int(inset.argmax())
    return {
        "halfSpan": half_span,
        "count": len(valid),
        "maxInsetPx": max(0.0, float(inset[peak])),
        "row": int(first_row + valid[peak] + half_span) if inset[peak] > 0 else None,
    }


def side_posterior(frame):
    """측면의 두피와 귀를 X 거리로 분리한다. 가려진 행은 오차 평균에서 빼고 개수를 남긴다."""
    _, mask, xyz = frame[:3]
    left = CENTERS[SIDE_SLOT] - CROP_HALF
    crop = slice(left, left + 2 * CROP_HALF)
    first = SIDE_POSTERIOR[0][0]
    band = slice(CROP_TOP + first, CROP_TOP + SIDE_POSTERIOR[-1][0] + 1)
    visible = mask[band, crop] & (xyz[band, crop, 0] > LATERAL_LIMIT_MM)
    edge = np.where(visible.any(axis=1), visible.argmax(axis=1), np.nan)
    rows = []
    for y, x in SIDE_POSTERIOR:
        position = edge[y - first]
        actual = int(position) if np.isfinite(position) else None
        rows.append({"row": y, "reference": x, "actual": actual})
    errors = [
        abs(row["actual"] - row["reference"])
        for row in rows
        if row["actual"] is not None
    ]
    return {
        "count": len(errors),
        "missing": len(rows) - len(errors),
        "inwardBends": [posterior_indent(edge, first, span) for span in HALF_SPANS],
        "meanAbsPx": float(np.mean(errors)) if errors else None,
        "rows": rows,
    }


def front_outline(actual, target):
    """정면 화면 왼쪽의 고정 높이에서 바깥 윤곽과 원화 사이의 거리를 잰다."""
    bands = [mask[FRONT_ROWS, : mask.shape[1] // 2] for mask in (actual, target)]
    if any(
        len(band) != FRONT_ROWS.stop - FRONT_ROWS.start or not band.any(axis=1).all()
        for band in bands
    ):
        raise ValueError("정면 귀 외곽에 전경이 없는 행이 있습니다.")
    delta = bands[0].argmax(axis=1) - bands[1].argmax(axis=1)
    return {
        "meanAbsPx": float(abs(delta).mean()),
        "maxAbsPx": int(abs(delta).max()),
        "delta": delta.tolist(),
    }


CENTERS = {1: 100, 2: 171, 3: 234, 5: 170, 6: 238, 7: 305}
ROWS = slice(178, 263)
SHEET = "ears.png"
REPORT = "outline.json"


def edge(mask, slot):
    """앞사선 슬롯 1은 화면 왼쪽 귀를 반전하여 동일한 방향으로 측정한다."""
    band = mask[ROWS]
    if not band.any(axis=1).all():
        raise ValueError("귀 외곽 행에 전경이 없습니다.")
    if slot != 1:
        band = band[:, ::-1]
    return mask.shape[1] - 1 - np.argmax(band, axis=1)


SECTION_HEIGHTS = (806, 812, 818, 824, 830)
SECTION_DEPTHS = tuple(range(6, 35))


def ear_sections(points, faces):
    """오른쪽 귀의 수평 절단면에서 뒤쪽 거리별 가장 바깥 교점의 X 좌표를 mm로 기록한다."""
    x, y, z = points.T * 1000
    local = (x > 55) & (y > 788) & (y < 850) & (z < 8) & (z > -50)
    triangles = points[faces[local[faces].any(axis=1)]] * 1000
    following = np.roll(triangles, -1, axis=1)
    rows = []
    for height in SECTION_HEIGHTS:
        crossed = (triangles[:, :, 1] < height) != (following[:, :, 1] < height)
        a, b = triangles[crossed], following[crossed]
        fraction = (height - a[:, 1]) / (b[:, 1] - a[:, 1])
        lines = (a + (b - a) * fraction[:, None]).reshape(-1, 2, 3)
        values = []
        for distance in SECTION_DEPTHS:
            crossed = (lines[:, 0, 2] < -distance) != (lines[:, 1, 2] < -distance)
            a, b = lines[crossed, 0], lines[crossed, 1]
            hits = a[:, 0] + (b[:, 0] - a[:, 0]) * (-distance - a[:, 2]) / (
                b[:, 2] - a[:, 2]
            )
            values.append(float(hits.max()) if len(hits) else None)
        rows.append({"heightMm": height, "outerXmm": values})
    return {"backMm": SECTION_DEPTHS, "rows": rows}


def profile(frame, slot, view):
    """이주를 가로지르는 높이 812mm의 측면 가시 깊이를 1mm 간격으로 표본화한다."""
    side = 1 if slot == 6 else -1
    points = np.array([[78 * side, 812, -i] for i in range(31)]) * 0.001
    pixels = depth_contours.project(points, slot, view)
    pixels[:, 1] -= (appearance.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2
    x, y = np.rint(pixels[:, :2]).astype(int).T
    depth = frame[y, x]
    return dict(
        depth=depth.tolist(), reliefMm=float(depth[6:15].max() - depth[15:23].min())
    )


def run(root, key, out, previous=ear_landmarks.SOURCE):
    entries = review.entries(root)
    path = root / trial.INPUTS / trial.DEPTH / head_sheet.ARCHIVE
    if hashlib.sha256(path.read_bytes()).hexdigest() != DEPTH_HASH:
        raise ValueError("r27.1 원화 깊이 파일을 확인하세요.")
    with np.load(path) as archive:
        masks = archive[trial.MASK]
    reports = []
    sheets = []
    for name in (previous, key):
        item = entries[name]
        views = fixed_views(root, item)
        blob = review.read_asset(root, item, review.MODEL)
        model = geometry.parse_binary_model(blob, readonly=True)
        points, faces = surface.read_part(model, 0)[2:4]
        frames = [render(points, faces, i, v) for i, v in enumerate(views)]
        errors = {}
        for i in (0, 1, 7, 4):
            delta = edge(np.isfinite(frames[i]), i) - edge(masks[i], i)
            errors[i] = dict(
                meanAbsPx=float(abs(delta).mean()),
                maxAbsPx=int(abs(delta).max()),
                delta=delta.tolist(),
            )
        reports.append(
            dict(
                reviewId=name,
                sha256=hashlib.sha256(blob).hexdigest(),
                outline=errors,
                sections=ear_sections(points, faces),
                posteriorSections=posterior_sections(points, faces),
                side={i: profile(frames[i], i, views[i]) for i in (2, 6)},
            )
        )
        _, png = trial.compare(blob, root / trial.INPUTS)
        sheets.append(
            np.asarray(Image.open(io.BytesIO(png))).reshape(8, 414, 3, 414, 3)
        )
    a, b = sheets
    rows = [
        np.hstack(
            [
                v[i, 123:283, j, x - 68 : x + 68]
                for v, j in [(a, 0), (a, 1), (b, 1), (a, 2), (b, 2)]
            ]
        )
        for i, x in CENTERS.items()
    ]
    text = json.dumps(reports, indent=2, allow_nan=False)
    out.mkdir(exist_ok=False)
    Image.fromarray(np.vstack(rows)).save(out / SHEET)
    (out / REPORT).write_text(text)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("key")
    parser.add_argument("out", type=Path)
    parser.add_argument("--previous", default=ear_landmarks.SOURCE)
    args = parser.parse_args()
    run(args.root.resolve(), args.key, args.out, args.previous)
