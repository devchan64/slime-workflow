"""등록된 두상의 실제 윗입술 절개선과 채색·무채색의 어두운 선을 분리해 비교한다."""

import argparse
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    appearance,
    depth_contours,
    head_sheet,
    lip_profile,
    shape_evidence,
    trial_review,
    work_review,
)

SLOTS = (0, 1, 2, 6, 7)
ZOOM = 4
WIDTH = 100
HEIGHT = 42
WINDOW = 6
CONTRAST = 12
OCCLUSION_MM = 0.001
SHEET = "lip-lines.png"
REPORT = "lip-lines.json"
PANEL_NAMES = ("Reference", "Vertex color", "Neutral light", "Visible upper rim")


rims = lip_profile.rims


def visible(projected, faces, line):
    """정점의 소수 픽셀 위치에서 모든 겹친 면의 깊이를 보간한다."""
    bounds = projected[line, :2]
    triangles = projected[faces]
    lo = triangles[:, :, :2].min(1)
    hi = triangles[:, :, :2].max(1)
    overlap = ((hi >= bounds.min(0)) & (lo <= bounds.max(0))).all(1)
    p, q, r = triangles[overlap].transpose(1, 0, 2)

    def cross(a, b):
        return a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]

    u, v = q - p, r - p
    area = cross(u, v)
    valid = abs(area) > 1e-10
    result = []
    for point in projected[line]:
        a = np.divide(cross(point - p, v), area, out=np.zeros_like(area), where=valid)
        b = np.divide(cross(u, point - p), area, out=np.zeros_like(area), where=valid)
        inside = valid & (a >= -1e-8) & (b >= -1e-8) & (a + b <= 1 + 1e-8)
        depth = p[:, 2] + a * u[:, 2] + b * v[:, 2]
        result.append(
            bool(inside.any() and depth[inside].max() <= point[2] + OCCLUSION_MM)
        )
    return np.array(result)


def dark_line(panel, x, y):
    """약한 대비와 창 끝의 최솟값은 보류한다. 밝기 골은 형상 기준점이 아니다."""
    if not (0 <= x < panel.shape[1] and WINDOW <= y < panel.shape[0] - WINDOW):
        return None
    column = panel[y - WINDOW : y + WINDOW + 1, x] @ shape_evidence.LUMA
    i = int(column.argmin())
    if (
        i in (0, len(column) - 1)
        or min(column[:i].max(), column[i + 1 :].max()) - column[i] < CONTRAST
    ):
        return None
    return int(y + i - WINDOW)


def line_stats(line, panel):
    """상하 이동 성분과 잔여 곡선 오차를 함께 남긴다. 원화의 암선은 절개 위치의 추정치다."""
    errors = np.asarray(
        [
            point["darkY"][panel] - point["y"]
            for point in line
            if point["darkY"][panel] is not None
        ]
    )
    offset = float(np.median(errors)) if errors.size else None
    return {
        "count": len(errors),
        "medianAbsolutePx": float(np.median(abs(errors))) if errors.size else None,
        "medianOffsetPx": offset,
        "centeredMeanAbsolutePx": float(abs(errors - offset).mean())
        if errors.size >= 2
        else None,
    }


def review(root, key, output):
    item = work_review.entries(root)[key]
    views = fixed_views(root, item)
    blob = work_review.read_asset(root, item, work_review.MODEL)
    points, faces, _, _ = shape_evidence.bind_geometry(blob, 0)
    upper, lower = rims(points, faces)
    gap = np.linalg.norm(points[upper] - points[lower], axis=1) * 1000
    all_points, all_faces, _ = trial_review.assembled(blob)
    _, png = trial_review.compare(blob, root / trial_review.INPUTS)
    size = head_sheet.SIZE
    tiles = np.asarray(Image.open(io.BytesIO(png))).reshape(
        trial_review.VIEW_COUNT, size, 3, size, 3
    )
    sheet = Image.new(
        "RGB", (4 * WIDTH * ZOOM, len(SLOTS) * (HEIGHT * ZOOM + 24)), "#122536"
    )
    draw = ImageDraw.Draw(sheet)
    rows = []
    for row, slot in enumerate(SLOTS):
        projected = depth_contours.project(all_points, slot, views[slot])
        projected[:, 1] -= (appearance.FRAME_IMAGE_SHAPE[0] - size) // 2
        seen = visible(projected, all_faces, upper)
        trace = projected[upper, :2]
        left, top = np.rint(trace.mean(0) - [WIDTH / 2, HEIGHT / 2]).astype(int)
        if (
            not seen.any()
            or left < 0
            or top < 0
            or left + WIDTH > size
            or top + HEIGHT > size
        ):
            raise ValueError("입술 검수 영역과 가림 상태를 확인하세요.")
        panels = tiles[slot].transpose(1, 0, 2, 3)[[0, 2, 1, 1]]
        line = []
        for i, (x, y) in enumerate(trace):
            if not seen[i]:
                continue
            dark = [dark_line(panel, round(x), round(y)) for panel in panels[:3]]
            line.append(
                {"vertex": int(upper[i]), "x": float(x), "y": float(y), "darkY": dark}
            )
        first = row * (HEIGHT * ZOOM + 24)
        for j, (panel, name) in enumerate(zip(panels, PANEL_NAMES, strict=True)):
            offset = j * WIDTH * ZOOM
            draw.text((offset + 5, first + 4), f"{slot}   {name}", fill="white")
            tile = Image.fromarray(panel[top : top + HEIGHT, left : left + WIDTH])
            sheet.paste(
                tile.resize((WIDTH * ZOOM, HEIGHT * ZOOM), Image.Resampling.NEAREST),
                (offset, first + 24),
            )
        for entry in line:
            x = (entry["x"] - left + 0.5) * ZOOM + offset
            y = (entry["y"] - top + 0.5) * ZOOM + first + 24
            draw.ellipse((x - 1.4, y - 1.4, x + 1.4, y + 1.4), fill="#00ebff")
        stats = [line_stats(line, panel) for panel in range(3)]
        rows.append(
            {"slot": slot, "visible": len(line), "stats": stats, "points": line}
        )
    data = {
        "reviewId": key,
        "sourceHash": item[work_review.MODEL]["sha256"],
        "centerGapMm": float(gap[len(gap) // 2]),
        "panels": PANEL_NAMES[:3],
        "views": rows,
    }
    output.mkdir(parents=True, exist_ok=False)
    (output / REPORT).write_text(json.dumps(data, indent=2, allow_nan=False))
    sheet.save(output / SHEET)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("review_id")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    review(args.project.resolve(), args.review_id, args.output)
