"""두상과 연결선은 고정하고 귀 뿌리의 연장부와 인접 띠를 평활화한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

from scripts import ear_primary_review as review
from scripts import ear_primary_stage as stage
from scripts.ear_root_bridge import boundary
from scripts.head_front_width import SHADE
from workflow.domains.modeling_studio import geometry, modeling, surface


def relax(points, faces, original_count, iterations):
    edges, counts, _ = surface.edge_table(faces)
    pairs = np.vstack([edges, edges[:, ::-1]])
    adj = csr_matrix((np.ones(len(pairs)), pairs.T), shape=(len(points), len(points)))
    degree = adj.sum(1).A
    movable = np.arange(len(points)) >= original_count
    for _ in range(3):
        movable |= (adj @ movable) > 0
    movable[edges[counts == 1].ravel()] = False
    result = points.copy()
    for _ in range(iterations):
        step = adj @ result / degree - result
        length = np.linalg.norm(step, axis=1, keepdims=True)
        step *= np.minimum(0.42, 0.00035 / np.maximum(length, 1e-12))
        result[movable] += step[movable]
    return result


def angles(head, ear, count):
    p, f = ear
    ids = boundary(p, f)
    d, nearest = cKDTree(head[0]).query(p[ids])
    if d.max() > 1e-7:
        raise ValueError("경계 틈")
    h = modeling.calculate_vertex_normals(head[0] * 1000, head[1])[nearest]
    n = modeling.calculate_vertex_normals(p * 1000, f)[ids]

    def stats(a, b):
        angle = np.degrees(np.arccos(np.clip((a * b).sum(1), -1, 1)))
        return np.percentile(angle, [50, 95, 100]).tolist()

    a, b, c = p[f].transpose(1, 0, 2)
    normals = np.cross(b - a, c - a)
    normals /= np.linalg.norm(normals, axis=1, keepdims=True)
    edge = np.vstack([f[:, [i, (i + 1) % 3]] for i in range(3)])
    face = np.tile(np.arange(len(f)), 3)
    order = np.lexsort(np.sort(edge, axis=1).T)
    sorted_edges = np.sort(edge[order], axis=1)
    match = (np.diff(sorted_edges, axis=0) == 0).all(1) & (
        sorted_edges[:-1, 1] >= count
    )
    first, second = face[order[:-1][match]], face[order[1:][match]]
    return {
        "rootNormals": stats(h, n),
        "patchDihedral": stats(normals[first], normals[second]),
    }


def shade(parts, views):
    canvas = Image.new("RGB", (900, 396))
    for i, (slot, (_, start)) in enumerate(review.VIEWS.items()):
        origin, axes = review.camera(slot, views)
        basis = axes / np.linalg.norm(axes, axis=1, keepdims=True)
        frame = np.zeros((414, 414), np.uint8)
        z = np.full(frame.shape, -np.inf)
        for p, f in parts:
            n = modeling.calculate_vertex_normals(p * 1000, f)
            positions = p * 1000 @ axes.T + origin
            ids, w = review.visible_triangle_samples(positions, f)
            ids = ids[:414]
            mask = ids >= 0
            corners = f[ids[mask]]
            weights = w[:414][mask]
            depth = (positions[corners, 2] * weights).sum(1)
            normal = (n[corners] * weights[:, :, None]).sum(1) @ basis.T
            normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-8)
            value = np.clip(90 + normal @ np.array([55, -90, 100]), 20, 245)
            frame[mask] = np.where(depth > z[mask], value, frame[mask])
            z[mask] = np.maximum(depth, z[mask])
        if slot == review.REAR:
            frame = frame[:, ::-1]
        canvas.paste(
            Image.fromarray(frame[150:282, start : start + 100]).resize((300, 396)),
            (300 * i, 0),
        )
    return canvas


def run(root, source, original, out, iterations, publish_review):
    views = json.loads((root / review.trial.INPUTS / review.trial.VIEWS).read_text())
    model = geometry.parse_binary_model((source / stage.MODEL).read_bytes())
    n = len(list(model.collect_mesh_parts()))
    head = surface.read_part(model, 0)[2:4]
    ear = surface.read_part(model, n - 2)[2:4]
    with np.load(original / review.SAMPLES) as data:
        count = len(data[review.BASE])
    points = relax(*ear, count, iterations)
    before = angles(head, ear, count)
    after = angles(head, (points, ear[1]), count)
    print(before, after, flush=True)
    for i, p in [(n - 2, points), (n - 1, points * surface.REFLECTION)]:
        part = surface.read_part(model, i)
        surface.write_part(model, part, p, part[3])
    blob = model.serialize_binary_model()
    h, l, r, metrics = stage.inspect(blob)
    metrics["seam"] = stage.ear_seam.inspect([h, l, r])
    print(metrics, flush=True)
    if (
        np.any(metrics["intersections"])
        or metrics["symmetryMm"] > 1e-4
        or not stage.ear_seam.aligned(metrics["seam"])
    ):
        raise ValueError("연결부 검사 오류")
    if not np.array_equal(h[0], head[0]):
        raise ValueError("두상 좌표 변경")
    sheet, scores = stage.compare(root, views, (h, l, r))
    metrics.update(
        views=scores,
        before=before,
        after=after,
        source=source.name,
        iterations=iterations,
    )
    print(scores)
    out.mkdir(exist_ok=False)
    (out / stage.MODEL).write_bytes(blob)
    sheet.save(out / stage.CHART)
    shade((h, l, r), views).save(out / SHADE)
    (out / stage.METRICS).write_text(json.dumps(metrics, indent=2, allow_nan=False))
    if publish_review:
        stage.register(
            root,
            out,
            scores,
            label="정면 기준 · 귀 뿌리 평활",
            images={stage.work.SHADED: SHADE},
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "original", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--iterations", type=int, default=16)
    parser.add_argument("--publish-review", action="store_true")
    run(**vars(parser.parse_args()))
