"""전체 두상에서 귀를 렌더하고 같은 인접면 집합으로 조형 전후 꺾임을 비교한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import head_ear_surface as ear
from scripts import head_material_review as material

SHEET = "ear-surface.png"
REPORT = "ear-surface.json"
LEFT = (40, 47, 109, 218, 268)
TOP = 154
WIDTH = 100
HEIGHT = 122
ZOOM = 3


def angles(points, faces):
    n = ear.normals(points, faces)
    n /= np.linalg.norm(n, axis=1)[:, None]
    edges = np.sort(np.stack([faces.ravel(), np.roll(faces, 1, 1).ravel()], 1))
    _, idx, c = np.unique(edges, axis=0, return_inverse=True, return_counts=True)
    if np.any(c > 2):
        raise ValueError("비다양체 모서리가 있습니다.")
    seq = np.argsort(idx.ravel()) // 3
    end = np.cumsum(c)[c == 2]
    dots = (n[seq[end - 1]] * n[seq[end - 2]]).sum(1)
    a = np.rad2deg(np.arccos(np.clip(dots, -1, 1)))
    return {
        "edges": len(a),
        "over45": int((a > 45).sum()),
        "over90": int((a > 90).sum()),
        "p95": float(np.percentile(a, 95)),
        "max": float(a.max()),
    }


def run(root, camera, before, after, out):
    trial = material.blink.ear.review.trial
    views = material.blink.ear.inputs(root, camera)[0]
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        refs = archive[trial.RGB]
    rows = []
    for slot, left in enumerate(LEFT):
        crop = refs[slot, TOP : TOP + HEIGHT, left : left + WIDTH]
        rows.append(
            [np.asarray(Image.fromarray(crop).resize((WIDTH * ZOOM, HEIGHT * ZOOM)))]
        )
    reports = []
    for folder in (before, after):
        blob = (folder / ear.helix.MODEL).read_bytes()
        model = ear.helix.geometry.parse_binary_model(blob, readonly=True)
        p, f = ear.helix.surface.read_part(model, 0)[2:4]
        if not reports:
            first = f
            local = f[ear.influence(p)[f].any(1)]
        elif not np.array_equal(first, f):
            raise ValueError("정점 연결이 다릅니다.")
        mesh = material.assemble(model)
        for slot, left in enumerate(LEFT):
            gray, tint, *_ = material.render(
                mesh, views, slot, window=(left, TOP, ZOOM)
            )
            rows[slot].extend(
                [img[: HEIGHT * ZOOM, : WIDTH * ZOOM] for img in (gray, tint)]
            )
        reports.append({"source": folder.name, **angles(p, local)})
    Image.fromarray(np.vstack([np.hstack(row) for row in rows])).save(out / SHEET)
    (out / REPORT).write_text(json.dumps(reports, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "camera", "before", "after", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))


def concha_shadow(sheet, views):
    """측면 원화와 두 조명의 이주 안쪽 명도 최저점 위치를 비교한다. 실제 깊이로 해석하지 않는다."""
    side = 2
    width = WIDTH * ZOOM
    height = HEIGHT * ZOOM
    if sheet.shape != (len(LEFT) * height, 4 * width, 3):
        raise ValueError("전체 귀 조명 비교표 크기를 확인하세요.")
    origin, axes = material.blink.ear.review.camera(side, views)
    y = np.arange(803, 816)
    points = np.column_stack([np.full(len(y), -70), y, np.zeros(len(y))])
    uv = points @ axes.T + origin
    rows = np.rint((uv[:, 1] - TOP + 0.5) * ZOOM - 0.5).astype(int) + side * height
    bounds = np.rint(
        (uv[0, 0] + axes[0, 2] * np.array([-22, -6]) - LEFT[side] + 0.5) * ZOOM - 0.5
    ).astype(int)
    if (
        bounds[0] < 0
        or bounds[1] > width
        or bounds[1] <= bounds[0]
        or np.any(rows // height != side)
    ):
        raise ValueError("측면 검수 카메라의 이개강 범위를 확인하세요.")
    data = []
    for column in (0, 2, 3):
        left, right = bounds + column * width
        green = sheet[rows, left:right, 1]
        data.append(green.argmin(1) / ZOOM)
    ref, key, fill = data
    return {
        "heightMm": y.tolist(),
        "keyMAEPx": float(np.abs(key - ref).mean()),
        "fillMAEPx": float(np.abs(fill - ref).mean()),
        "lightShiftPx": float(np.abs(key - fill).mean()),
        "keySignedPx": (key - ref).tolist(),
        "fillSignedPx": (fill - ref).tolist(),
    }
