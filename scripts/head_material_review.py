"""원화·무채색·임시 피부색·뒷면 노출을 동일한 가시 삼각형으로 비교한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import head_blink_views as blink
from workflow.domains.modeling_studio import appearance, ocular_rig

SHEET = "material-review.png"
DETAIL = "material-eyes.png"
KEY = "material-key.json"
REPORT = "material-review.json"
SKIN = np.array([255, 185, 132])
BACK = np.array([255, 0, 110])
SLOTS = (0, 1, 7)
EYE_ROWS = slice(151, 231)
SIZE = blink.SIZE


def assemble(model, *, use_materials=False):
    points, faces, colors, labels = [], [], [], []
    offset = 0
    for index in range(len(list(model.collect_mesh_parts()))):
        _, primitive, p, f, _ = blink.surface.read_part(model, index)
        field = primitive[ocular_rig.ATTRIBUTES].get(appearance.VERTEX_COLOR_FIELD)
        if use_materials:
            values, texture = appearance.load_surface_attributes(model, primitive, p)
            if texture is not None:
                raise ValueError("정점색과 기본 재질만 지원하는 두상 검수입니다.")
            color = 255 * np.clip(values[:, :3], 0, 1) ** (1 / 2.2)
        elif field is None:
            if index:
                raise ValueError("검수할 부품의 정점색이 없습니다.")
            color = np.broadcast_to(SKIN, p.shape)
        else:
            color = 255 * np.clip(model.read_accessor_values(field)[:, :3], 0, 1) ** (
                1 / 2.2
            )
        points.append(p * 1000)
        faces.append(f + offset)
        colors.append(color)
        labels.append(np.full(len(f), index))
        offset += len(p)
    p, f = np.vstack(points), np.vstack(faces)
    return (
        p,
        f,
        blink.modeling.calculate_vertex_normals(p, f),
        np.vstack(colors),
        np.concatenate(labels),
    )


def rim_report(parts, positions, globes):
    """화면에서 안구와 상하좌우로 인접한 피부 표본에서 구면까지의 거리를 잰다."""
    result = []
    for index, (center, radius) in enumerate(globes, 1):
        eye = np.pad(parts == index, 1)
        near = eye[:-2, 1:-1] | eye[2:, 1:-1] | eye[1:-1, :-2] | eye[1:-1, 2:]
        samples = positions[near & (parts == 0)]
        if len(samples):
            gap = np.linalg.norm(samples - center, axis=1) - radius
            result.append(
                {
                    "part": index,
                    "count": len(samples),
                    "medianMm": float(np.median(gap)),
                    "p95Mm": float(np.percentile(gap, 95)),
                }
            )
    return result


KEY_LIGHT = (90, 55, -90, 100)
FILL_LIGHT = (145, 0, -35, 65)


def zoom_pixels(xy, left, top, zoom):
    """원본 픽셀 중심에 맞춰 투영 좌표만 확대한다. 깊이 및 광원은 유지한다."""
    if type(zoom) is not int or zoom < 1 or not np.isfinite([left, top]).all():
        raise ValueError("검수 창의 좌표와 양의 정수 배율이 필요합니다.")
    return (xy - [left, top] + 0.5) * zoom - 0.5


def render(mesh, views, slot, globes=(), *, light=KEY_LIGHT, window=None):
    p, f, n, color, labels = mesh
    origin, axes = blink.ear.review.camera(slot, views)
    basis = axes / np.linalg.norm(axes, axis=1, keepdims=True)
    projected = p @ axes.T + origin
    if window is not None:
        left, top, zoom = window
        projected[:, :2] = zoom_pixels(projected[:, :2], left, top, zoom)
    ids, w = appearance.visible_triangle_samples(projected, f)
    ids = ids[:SIZE]
    mask = ids >= 0
    corners = f[ids[mask]]
    weights = w[:SIZE][mask, :, None]
    normal = (n[corners] * weights).sum(1) @ basis.T
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-8)
    shade = np.clip(light[0] + normal @ np.asarray(light[1:]), 20, 245)
    gray = np.zeros((SIZE, SIZE, 3), np.uint8)
    gray[mask] = shade[:, None]
    tinted = np.zeros_like(gray)
    tinted[mask] = np.clip(
        (color[corners] * weights).sum(1) * (0.45 + 0.6 * shade[:, None] / 225), 0, 255
    )
    a, b, c = p[corners].transpose(1, 0, 2)
    back = np.zeros_like(mask)
    back[mask] = (np.cross(b - a, c - a) @ basis[2] < 0) & (labels[ids[mask]] == 0)
    diagnostic = gray.copy()
    diagnostic[back] = BACK
    parts = np.full(mask.shape, -1)
    parts[mask] = labels[ids[mask]]
    positions = np.zeros((*mask.shape, 3))
    positions[mask] = (p[corners] * weights).sum(1)
    return gray, tinted, diagnostic, back, rim_report(parts, positions, globes)


def run(root, source, candidate, out):
    from workflow.domains.modeling_studio import replay_review

    trial = blink.ear.review.trial
    root = root.resolve()
    inputs = root / trial.INPUTS
    fingerprints = replay_review._fingerprints(inputs)
    views = blink.ear.inputs(root, source)[0]
    data = (candidate / blink.ear.stage.MODEL).read_bytes()
    mesh = assemble(blink.geometry.parse_binary_model(data, readonly=True))
    p, f, _, _, labels = mesh
    globes = []
    for index in (1, 2):
        vertices = p[np.unique(f[labels == index])]
        center = (vertices.min(0) + vertices.max(0)) / 2
        radii = np.linalg.norm(vertices - center, axis=1)
        if np.ptp(radii) > 0.01:
            raise ValueError("독립 구형 안구를 확인하세요.")
        globes.append((center, np.mean(radii)))
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        refs = archive[trial.RGB]
        masks = archive[trial.MASK].astype(bool)
    scores = []
    rows = []
    report = []
    for slot in range(blink.SLOTS):
        gray, tint, diag, back, rims = render(mesh, views, slot, globes)
        visible = gray[:, :, 0] > 0
        target = masks[slot]
        scores.append(float((target & visible).sum() / (target | visible).sum()))
        rows.append(np.hstack([refs[slot], gray, tint, diag]))
        report.append(
            {
                "slot": slot,
                "rims": rims,
                "skinBackPixels": int(back.sum()),
                "eyeBandBackPixels": int(back[EYE_ROWS].sum()),
            }
        )
    if fingerprints != replay_review._fingerprints(inputs):
        raise ValueError("검수 중 원화 입력이 변경됐습니다.")
    key = {
        "inputs": fingerprints,
        "views": views,
        "columns": [{"sha256": hashlib.sha256(data).hexdigest(), "iou": scores}],
    }
    out.mkdir(exist_ok=False)
    (out / KEY).write_text(json.dumps(key, indent=2))
    Image.fromarray(np.vstack(rows)).save(out / SHEET)
    Image.fromarray(np.vstack([rows[i][EYE_ROWS] for i in SLOTS])).save(out / DETAIL)
    (out / REPORT).write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "candidate", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))


def eye_comparison(before, after):
    """같은 검수 카메라의 원화와 두 채색 렌더를 눈별로 나란히 배치한다."""
    sheet = Image.new("RGB", (900, 900))
    for column, folder in enumerate((before, after), 1):
        with Image.open(folder / DETAIL) as plate:
            for row, x in enumerate((150, 264, 214, 333, 80, 194)):
                top = row // 2 * 80 + 16
                for dest in (0, 1) if column == 1 else (2,):
                    center = x + (2 * SIZE if dest else 0)
                    crop = plate.crop((center - 50, top, center + 50, top + 50))
                    sheet.paste(crop.resize((300, 150)), (300 * dest, 150 * row))
    return sheet
