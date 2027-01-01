"""정면 기준 전체 단면 생성. 기존 GLB와 대각 원화는 읽지 않는다."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d
from scipy.spatial import cKDTree

from scripts import ear_primary_stage as stage
from scripts import head_front_mapping as mapping
from scripts import head_front_width as widths
from workflow.domains.modeling_studio import (
    geometry,
    modeling,
    surface,
    topology,
)
from workflow.domains.modeling_studio import mannequin_head as head
from workflow.domains.modeling_studio import mannequin_socket as socket

review = stage.review
PAIR = "pair.glb"
SHADE = "clay.png"
REFERENCE = "reference.png"
COLOR = [0.82, 0.61, 0.45, 1.0]
GLOBE = [0.92, 0.89, 0.8, 1.0]


def contour_fit(p, f, mirror, views, masks, fields, slots):
    fitted, _ = head.fit(p, f, mirror, views, masks, fields, slots=slots)
    return fitted


def side_place(p, f, mirror, views, masks, fields):
    slot = review.SIDE
    fitted = contour_fit(p, f, mirror, views, masks, fields, (slot,))
    result = p.copy()
    result[:, 2] = fitted[:, 2]
    ref = masks[slot]
    origin, axes = review.camera(slot, views)
    for _ in range(2):
        world = head.world(result)
        _, mask = review.projected(world * 1000, f, views, slot, ref.shape)
        pixel = world * 1000 @ axes.T + origin
        y = np.arange(len(ref))
        valid = ref.any(1) & mask.any(1) & (y > 29) & (y < 380)
        left = mask.argmax(1)
        right = mask.shape[1] - 1 - mask[:, ::-1].argmax(1)
        low = ref.argmax(1) - left
        high = mask[:, ::-1].argmax(1) - ref[:, ::-1].argmax(1)
        t = np.clip(
            (pixel[:, 0] - np.interp(pixel[:, 1], y, left))
            / np.maximum(1, np.interp(pixel[:, 1], y, right - left)),
            0,
            1,
        )

        def sample(delta, pixel=pixel, y=y, valid=valid):
            return np.interp(
                pixel[:, 1],
                y,
                gaussian_filter1d(np.where(valid, delta, 0.0).clip(-7, 7), 6),
            )

        step = (1 - t) ** 6 * sample(low) + t**6 * sample(high)
        result[:, 2] += 0.42 * (step + step[mirror]) * 1.55 / axes[0, 2]
    return result


def fair_chart(points, mirror):
    """불균일한 고리 간격을 고려해 귀 위아래의 급격한 꺾임과 수평 잔물결을 완화한다."""
    result = points.copy()
    ring = result[1:-1].reshape(-1, head.N * 2, 3)
    x, y, _z = ring.transpose(2, 0, 1)
    band = (
        head.smooth((abs(x) - 75) / 25)
        * head.smooth((y - 120) / 30)
        * head.smooth((295 - y) / 30)
    )
    soft = gaussian_filter1d(ring, 4, axis=0)
    tight = gaussian_filter1d(ring, 1.7, axis=0)
    center = head.smooth((abs(x) - 18) / 42)
    ring[:] += band[:, :, None] * 0.8 * (soft - ring) + (1 - band[:, :, None]) * (
        0.12 + 0.58 * center[:, :, None]
    ) * (tight - ring)
    return (result + result[mirror] * [-1, 1, 1]) / 2


def serialize(parts):
    model = geometry.StudioBinaryModel()
    for name, (p, f), sign in zip(socket.PART_NAMES, parts, (0, 1, -1), strict=False):
        pivot = head.world(socket.EYE_CENTER * [sign, 1, 1]) if sign else np.zeros(3)
        node = modeling.append_mesh_geometry(
            model, name, p - pivot, f, GLOBE if sign else COLOR
        )
        model.nodes[node]["translation"] = pivot.tolist()
    return model.serialize_binary_model()


def build(root):
    inputs = root / review.trial.INPUTS
    if (
        hashlib.sha256((inputs / REFERENCE).read_bytes()).hexdigest()
        != head.REFERENCE_HASH
    ):
        raise ValueError("원화 해시 오류")
    views = json.loads((inputs / review.trial.VIEWS).read_text())
    aligned = [dict(v) for v in views]
    masks = np.zeros((5, 414, 414), bool)
    fields = np.zeros_like(masks, dtype=float)
    with np.load(inputs / review.trial.DEPTH / review.trial.head_sheet.ARCHIVE) as data:
        if str(data["sha256"]) != head.REFERENCE_HASH:
            raise ValueError("깊이 캐시 해시 오류")
        front = data[review.trial.MASK][0].astype(bool)
        for slot in review.VIEWS:
            mask = data[review.trial.MASK][slot].astype(bool)
            depth = data[review.trial.DEPTH][slot]
            if slot == review.REAR:
                mask, depth = mask[:, ::-1], depth[:, ::-1]
            field, keep, *_ = mapping.remap(front, mask, depth, slot)
            if slot == review.REAR:
                field, keep = field[:, ::-1], keep[:, ::-1]
                aligned[slot] = dict(
                    views[0], slot=slot, yaw=180.0, offsetX=-1 - views[0]["offsetX"]
                )
            fields[slot] = np.where(keep, field, 0)
            masks[slot] = keep
    p, f, mirror = head.generate(fields, masks)
    p = contour_fit(p, f, mirror, aligned, masks, fields, (review.FRONT, review.REAR))
    raw = head.world(p)
    _, current = review.projected(raw * 1000, f, views, 0, front.shape)
    shifted = widths.change(raw, views, front, current)
    p[:, 0] = shifted[:, 0] * 1550
    pair = serialize([(head.world(p), f)])
    q = side_place(p, f, mirror, aligned, masks, fields)
    q = fair_chart(q, mirror)
    skin, faces, _ = socket.shell(q, np.zeros_like(q), f)
    parts = [(head.world(skin), faces)]
    for sign in (1, -1):
        globe, tri, _ = socket.globe(sign)
        parts.append((head.world(globe), tri))
    return pair, serialize(parts), views


def run(root, out, publish_review=False):
    mapping.validate_mapping(root)
    start = time.perf_counter()
    pair, blob, views = build(root)
    print("generated", time.perf_counter() - start, flush=True)
    saved = geometry.parse_binary_model(blob, readonly=True)
    parts = [surface.read_part(saved, i)[2:4] for i in range(3)]
    p, f = parts[0]
    print(len(p), len(f), flush=True)
    clearance = [
        socket.rotation_clearance(
            p, f, parts[i][0], head.world(socket.EYE_CENTER * [s, 1, 1])
        )
        * 1000
        for i, s in [(1, 1), (2, -1)]
    ]
    print("clearance", clearance, flush=True)
    out.mkdir(exist_ok=False)
    (out / PAIR).write_bytes(pair)
    (out / stage.MODEL).write_bytes(blob)
    stats = draw(root, parts, views, out)
    stats["eyeClearanceMm"] = clearance
    stats["symmetryMm"] = float(
        cKDTree(p).query(p * surface.REFLECTION)[0].max() * 1000
    )
    stats["intersections"] = [
        topology.self_intersections(*part)["count"] for part in parts
    ]
    stats["sourceHash"] = head.REFERENCE_HASH
    stats["closed"] = all(
        not wrong and np.all(counts == 2)
        for _, counts, wrong in (surface.edge_table(tri) for _, tri in parts)
    )
    stats["seconds"] = time.perf_counter() - start
    print(stats, flush=True)
    (out / stage.METRICS).write_text(json.dumps(stats, indent=2))
    if (
        not stats["closed"]
        or any(stats["intersections"])
        or min(clearance) <= 0
        or stats["symmetryMm"] > 1e-4
    ):
        raise ValueError("신규 두상의 위상과 대칭을 확인하세요.")
    if publish_review:
        scores = {slot: {"iou": iou} for slot, iou in stats["iou"].items()}
        stage.register(
            root,
            out,
            scores,
            label="신규 전체 두상 · 정면 기준",
            images={stage.work.SHADED: SHADE},
            integrated=True,
        )


def draw(root, parts, views, out):
    sheet = Image.new("RGB", (1242, 1242))
    scores = {}
    with np.load(
        root
        / review.trial.INPUTS
        / review.trial.DEPTH
        / review.trial.head_sheet.ARCHIVE
    ) as data:
        for i, slot in enumerate(review.VIEWS):
            rgb = data[review.trial.RGB][slot]
            ref = data[review.trial.MASK][slot].astype(bool)
            image = render(parts, views, slot)
            mask = image > 0
            scores[slot] = float((ref & mask).sum() / (ref | mask).sum())
            overlay = rgb.copy()
            overlay[mask & ~ref] = [245, 47, 74]
            overlay[ref & ~mask] = [28, 180, 246]
            for j, panel in enumerate((rgb, image, overlay)):
                sheet.paste(Image.fromarray(panel), (414 * i, 414 * j))
    sheet.crop((0, 414, 1242, 828)).save(out / SHADE)
    sheet.save(out / stage.CHART)
    print(scores, flush=True)
    return {"iou": scores}


def render(parts, views, slot):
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
    return frame


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--publish-review", action="store_true")
    run(**vars(parser.parse_args()))
