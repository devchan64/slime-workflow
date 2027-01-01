"""귀 뒤쪽 실제 삼각형 단면과 두상 고정 카메라를 함께 확인한다."""

import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    depth_contours,
    geometry,
    head_sheet,
    rear_ear,
    shape_evidence,
    surface,
    trial_review,
    work_review,
)

HEIGHTS = np.arange(805, 827)
LATERAL = np.arange(74, 87)
SLOTS = (3, 4, 5)
PROFILE = "sections.png"
REPORT = "metrics.json"
SHEET = "comparison.png"
COLORS = ("#ffbf56", "#27ddd4")


def sample(points, faces):
    """같은 XY를 지나는 면 중 가장 뒤에 있는 Z를 선형 보간한다."""
    xyz = points * 1000
    x, y, z = xyz.T
    region = (x >= 70) & (x <= 90) & (y >= 800) & (y <= 831) & (z < -20)
    triangles = xyz[faces[region[faces].any(1)]]
    a, b, c = triangles.transpose(1, 0, 2)
    basis = np.stack([b[:, :2] - a[:, :2], c[:, :2] - a[:, :2]], axis=2)
    valid = abs(np.linalg.det(basis)) > 1e-9
    a, b, c = a[valid], b[valid], c[valid]
    inv = np.linalg.inv(basis[valid])
    sections = []
    for height in HEIGHTS:
        xy = np.column_stack((LATERAL, np.full_like(LATERAL, height)))
        u, v = np.einsum("ijk,ilk->jil", inv, xy[None, :, :] - a[:, None, :2])
        inside = (u >= -1e-8) & (v >= -1e-8) & (u + v <= 1 + 1e-8)
        depth = a[:, 2, None] + u * (b - a)[:, 2, None] + v * (c - a)[:, 2, None]
        sections.append(np.where(inside, depth, np.inf).min(axis=0))
    result = np.array(sections)
    if not np.isfinite(result).all():
        raise ValueError("귀 뒤 단면의 유효 표본이 부족합니다.")
    return result


def chart(sections):
    image = Image.new("RGB", (960, 380), "#10202c")
    draw = ImageDraw.Draw(image)
    for i, color in enumerate(COLORS):
        draw.text((20 + 200 * i, 12), ("r27.92", "Trial")[i], fill=color, font_size=20)
    for col, h in enumerate((807, 815, 823)):
        x = col * 320 + 25
        draw.text((x, 55), f"Y = {h} mm", fill="white", font_size=17)
        for row in range(12):
            draw.line((x, 95 + 22 * row, x + 264, 95 + 22 * row), fill="#385062")
        for data, color in zip(sections, COLORS, strict=True):
            values = data[h - HEIGHTS[0]]
            draw.line(
                [
                    (x + 22 * j, 95 + 22 * (-value - 30))
                    for j, value in enumerate(values)
                ],
                fill=color,
                width=3,
            )
    return image


def run(root, key, output):
    entries = work_review.entries(root)
    records = [entries[k] for k in (rear_ear.SOURCE, key)]
    views = fixed_views(root, records[0])
    if views != fixed_views(root, records[1]):
        raise ValueError("두 검수본의 카메라가 다릅니다.")
    blobs = [work_review.read_asset(root, item, work_review.MODEL) for item in records]
    if hashlib.sha256(blobs[0]).hexdigest() != rear_ear.DIGEST:
        raise ValueError("기준본 해시가 다릅니다.")
    skins = [
        surface.read_part(geometry.parse_binary_model(blob, readonly=True), 0)[2:4]
        for blob in blobs
    ]
    sections = [sample(*skin) for skin in skins]
    with np.load(
        root / trial_review.INPUTS / trial_review.DEPTH / head_sheet.ARCHIVE
    ) as archive:
        rgb = archive[trial_review.RGB]
    rows = []
    for slot in SLOTS:
        view = views[slot]
        anchors = depth_contours.project(
            np.array([[0.079, 0.815, -0.036], [-0.079, 0.815, -0.036]]), slot, view
        )
        x, y = np.rint(anchors[anchors[:, 2].argmax(), :2]).astype(int)
        if slot == 4:
            x = round(anchors[:, 0].max())
        panels = [rgb[slot]]
        for points, faces in skins:
            _, mask, _, shades, *_ = shape_evidence.project(points, faces, slot, view)
            gray = shades.mean(2).astype("uint8")
            gray[~mask] = 255
            top = (len(mask) - head_sheet.SIZE) // 2
            panels.append(
                np.repeat(gray[top : top + head_sheet.SIZE, :, None], 3, axis=2)
            )
        y -= top
        rows.append(
            np.hstack([panel[y - 53 : y + 53, x - 38 : x + 38] for panel in panels])
        )
    sheet = Image.fromarray(np.vstack(rows))
    metrics = []
    for blob, section in zip(blobs, sections, strict=True):
        changes = abs(np.diff(section, n=2, axis=1))
        metrics.append(
            dict(
                sha256=hashlib.sha256(blob).hexdigest(),
                meanSecondDifferenceMm=float(changes.mean()),
                p95Mm=float(np.percentile(changes, 95)),
                depthMm=section.tolist(),
            )
        )
    output.mkdir(parents=True, exist_ok=False)
    sheet.resize((sheet.width * 3, sheet.height * 3)).save(output / SHEET)
    chart(sections).save(output / PROFILE)
    (output / REPORT).write_text(
        json.dumps(
            dict(heights=HEIGHTS.tolist(), lateral=LATERAL.tolist(), models=metrics),
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("key")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.project.resolve(), args.key, args.output)
