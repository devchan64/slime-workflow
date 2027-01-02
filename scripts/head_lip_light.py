"""정면 입술의 밝은 점을 부품 노출, 직접광 차폐, 환경광 차폐로 구분한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import head_ear_light as light
from scripts import head_oral_preview as oral

SHEET = "lip-light.png"
REPORT = "lip-light.json"
LIGHT = np.array([55.0, -90.0, 100.0])
WINDOW = (207, 286)
CROP = (42, 147, 372, 347)
SCALE = 4
CENTER = 207
ANGLES = (0, 6, 12)


def illumination(points, normals, triangles, basis):
    """mm 좌표에서 주광 방향과 주변 반구의 가림을 각각 계산한다."""
    margin = light.DISTANCE_MM + light.BIAS_MM
    nearby = (
        (triangles.max(1) >= points.min(0) - margin)
        & (triangles.min(1) <= points.max(0) + margin)
    ).all(1)
    tree = light.hierarchy(triangles[nearby] if nearby.any() else triangles)
    direction = LIGHT @ basis
    direction /= np.linalg.norm(direction)
    ambient = light.visibility(
        points, normals, *tree, light.sphere(light.RAYS), light.DISTANCE_MM
    )
    # 넓은 광원의 방향을 고정 표본으로 근사해 좁은 홈의 그림자 경계를 완화한다.
    rays = direction + 0.28 * light.sphere(24)
    rays /= np.linalg.norm(rays, axis=1, keepdims=True)
    direct = light.visibility(points, normals, *tree, rays, light.DISTANCE_MM)
    diffuse = normals @ basis.T @ LIGHT
    original = np.clip(90 + diffuse, 20, 245)
    shaded = np.clip(
        (90 + np.minimum(diffuse, 0)) * ambient + np.maximum(diffuse, 0) * direct,
        20,
        245,
    )
    return original, shaded, ambient, direct


def inspect(parts, camera):
    origin, axes = camera
    basis = axes / np.linalg.norm(axes, axis=1, keepdims=True)
    points = np.vstack([p for p, _ in parts]) * 1000
    offsets = np.cumsum([0] + [len(p) for p, _ in parts[:-1]])
    faces = np.vstack(
        [f + offset for (_, f), offset in zip(parts, offsets, strict=True)]
    )
    projected = points @ axes.T + origin
    projected[:, :2] = (projected[:, :2] - WINDOW) * SCALE + CENTER
    ids, weights = oral.ear.review.visible_triangle_samples(projected, faces)
    left, top, right, bottom = CROP
    region = ids[top:bottom, left:right]
    valid = region >= 0
    if not valid.any():
        raise ValueError("정면 입술 검수 창에 두상이 없습니다.")
    corners = faces[region[valid]]
    w = weights[top:bottom, left:right][valid][:, :, None]
    samples = (points[corners] * w).sum(1)
    normals = oral.ear.fresh.modeling.calculate_vertex_normals(points, faces)
    normal = (normals[corners] * w).sum(1)
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-8)
    original, shaded, ambient, direct = illumination(
        samples, normal, points[faces], basis
    )
    owners = np.searchsorted(offsets, corners[:, 0], side="right") - 1

    def image(values):
        frame = np.zeros(region.shape, np.uint8)
        frame[valid] = values
        return frame

    panel = np.hstack(
        [
            image(original),
            image(shaded),
            image(ambient * 255),
            image((owners != 0) * 255),
        ]
    )
    stats = {
        "visiblePixels": np.bincount(owners, minlength=len(parts)).tolist(),
        "brightOccludedSkin": int(
            np.count_nonzero((owners == 0) & (original > 180) & (direct < 0.5))
        ),
    }
    return panel, stats


def run(source, out, camera):
    blob = (source / oral.ear.stage.MODEL).read_bytes()
    model = oral.geometry.parse_binary_model(blob, readonly=True)
    names = [model.nodes[node].get("name") for node, *_ in model.collect_mesh_parts()]
    rows = []
    results = []
    for angle in ANGLES:
        panel, stats = inspect(oral.pose(model, angle), camera)
        rows.append(panel)
        results.append(dict(angle=angle, **stats))
    out.mkdir(exist_ok=False)
    Image.fromarray(np.vstack(rows)).save(out / SHEET)
    (out / REPORT).write_text(
        json.dumps(
            {
                "sourceHash": hashlib.sha256(blob).hexdigest(),
                "parts": names,
                "poses": results,
                "zoom": SCALE,
                "crop": CROP,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    trial = oral.ear.review.trial
    root = args.root.resolve()
    reference = root / trial.INPUTS / oral.ear.fresh.REFERENCE
    if (
        hashlib.sha256(reference.read_bytes()).hexdigest()
        != oral.ear.fresh.head.REFERENCE_HASH
    ):
        raise ValueError("마네킨 r27.1 전용 정면 검수 창입니다.")
    views = json.loads((root / trial.INPUTS / trial.VIEWS).read_text())
    run(args.source, args.out, oral.ear.review.camera(oral.ear.review.FRONT, views))
