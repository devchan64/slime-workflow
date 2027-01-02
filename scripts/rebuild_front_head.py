"""정면 기준 전체 단면 생성. 기존 GLB와 대각 원화는 읽지 않는다."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import distance_transform_edt, gaussian_filter1d, map_coordinates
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
PLACED = "side-outline.glb"
CONTOURED = "side-contour.glb"
PROJECTED = "projection.glb"
SIDE_REPORT = "side-protection.json"
PROTECTED = (review.FRONT, review.REAR)
# r27.1 기본형에서만 쓰는 자동 진행 하한이며 최종 8방향 평가와 별개다.
MIN_PAIR_IOU = 0.96
TRIAL_SCALES = (1.0, 0.5, 0.25)

EIGHT_CHART = "eight-views.png"
VIEW_COUNT = 8
SHADE = "clay.png"
REFERENCE = "reference.png"
COLOR = [0.82, 0.61, 0.45, 1.0]
GLOBE = [0.92, 0.89, 0.8, 1.0]


def contour_fit(p, f, mirror, views, masks, fields, slots):
    fitted, _ = head.fit(p, f, mirror, views, masks, fields, slots=slots)
    return fitted


def side_place(p, f, mirror, views, masks):
    """측면 깊이장은 읽지 않고 앞끝과 뒤끝만 맞춘다."""
    slot = review.SIDE
    result = p.copy()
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


def silhouettes(points, faces, views, masks):
    world = head.world(points) * 1000
    return {
        slot: review.projected(world, faces, views, slot, masks[slot].shape)[1]
        for slot in review.VIEWS
    }


def overlap(actual, masks):
    return {
        slot: float(np.sum(mask & masks[slot]) / np.sum(mask | masks[slot]))
        for slot, mask in actual.items()
    }


def changed_pixels(before, after):
    return {
        slot: int(np.count_nonzero(before[slot] ^ after[slot])) for slot in review.VIEWS
    }


def interior_weights(points, mirror, views, outlines):
    """세 방향 중 한 곳이라도 외곽에 닿으면 대칭 정점까지 함께 보호한다."""
    weight = np.ones(len(points))
    for slot, mask in outlines.items():
        origin, axes = review.camera(slot, views)
        pixel = head.world(points) * 1000 @ axes.T + origin
        distance = map_coordinates(
            distance_transform_edt(mask), pixel[:, [1, 0]].T, order=1
        )
        weight = np.minimum(weight, head.smooth((distance - 3) / 6))
    return np.minimum(weight, weight[mirror])


def guarded_contours(points, faces, mirror, aligned, masks, fields, views, raw_masks):
    """측면 표면 보정으로 원본과 정합 좌표의 가시 외곽이 달라지면 강도를 낮추거나 되돌린다."""
    raw = silhouettes(points, faces, views, raw_masks)
    mapped = silhouettes(points, faces, aligned, masks)
    stats = {
        "before": overlap(raw, raw_masks),
        "mappedBefore": overlap(mapped, masks),
        "trials": [],
        "strength": 0.0,
    }
    if any(stats["before"][slot] < MIN_PAIR_IOU for slot in PROTECTED):
        return points.copy(), stats
    weights = np.minimum(
        interior_weights(points, mirror, views, raw),
        interior_weights(points, mirror, aligned, mapped),
    )
    fitted = contour_fit(points, faces, mirror, aligned, masks, fields, (review.SIDE,))
    for strength in TRIAL_SCALES:
        candidate = points + (fitted - points) * (strength * weights[:, None])
        after = silhouettes(candidate, faces, views, raw_masks)
        adjusted = silhouettes(candidate, faces, aligned, masks)
        raw_diff = changed_pixels(raw, after)
        mapped_diff = changed_pixels(mapped, adjusted)
        stats["trials"].append(
            {
                "strength": strength,
                "changedPx": raw_diff,
                "mappedChangedPx": mapped_diff,
            }
        )
        if not any(raw_diff.values()) and not any(mapped_diff.values()):
            stats["strength"] = strength
            return candidate, stats
    return points.copy(), stats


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


def build(
    root,
    *,
    checkpoints=None,
    mapped=None,
    temple_fill=False,
    temple_fair=False,
    temple_restore=False,
):
    inputs = root / review.trial.INPUTS
    if (
        hashlib.sha256((inputs / REFERENCE).read_bytes()).hexdigest()
        != head.REFERENCE_HASH
    ):
        raise ValueError("원화 해시 오류")
    views = json.loads((inputs / review.trial.VIEWS).read_text())
    aligned = [dict(v) for v in views]
    fields, masks, raw_masks = mapping.load_fields(root, mapped)
    front = raw_masks[review.FRONT]
    aligned[review.REAR] = dict(
        views[0], slot=review.REAR, yaw=180.0, offsetX=-1 - views[0]["offsetX"]
    )
    p, f, mirror = head.generate(fields, masks)
    p = contour_fit(p, f, mirror, aligned, masks, fields, (review.FRONT, review.REAR))
    raw = head.world(p)
    _, current = review.projected(raw * 1000, f, views, 0, front.shape)
    shifted = widths.change(raw, views, front, current)
    p[:, 0] = shifted[:, 0] * 1550
    pair = serialize([(head.world(p), f)])
    pair_masks = silhouettes(p, f, views, raw_masks)
    safe = interior_weights(p, mirror, views, pair_masks)
    smooth = p + (fair_chart(p, mirror) - p) * safe[:, None]
    placed = side_place(smooth, f, mirror, aligned, masks)
    q, report = guarded_contours(
        placed, f, mirror, aligned, masks, fields, views, raw_masks
    )
    if checkpoints is not None:
        report["pair"] = overlap(pair_masks, raw_masks)
        report["maxContourMoveMm"] = float(
            np.linalg.norm(head.world(q) - head.world(placed), axis=1).max() * 1000
        )
        checkpoints[PLACED] = serialize([(head.world(placed), f)])
        checkpoints[CONTOURED] = serialize([(head.world(q), f)])
        checkpoints[SIDE_REPORT] = json.dumps(report, indent=2).encode()
    if temple_fill or temple_fair or temple_restore:
        from scripts import head_projected_patch

        candidate = (
            head_projected_patch.fair_temple(
                q,
                f,
                mirror,
                views,
                steps=45 if temple_restore else 22,
                restore_width=temple_restore,
            )
            if temple_fair or temple_restore
            else head_projected_patch.apply(q, f, mirror, views, front.shape)
        )
        for camera_set, reference in ((views, raw_masks), (aligned, masks)):
            before = silhouettes(q, f, camera_set, raw_masks)
            after = silhouettes(candidate, f, camera_set, raw_masks)
            if temple_restore:
                old = overlap(before, reference)
                new = overlap(after, reference)
                if any(new[slot] < old[slot] for slot in old):
                    raise ValueError(f"귀 위 복원 후 실루엣 퇴행 {old} → {new}")
            elif any(changed_pixels(before, after).values()):
                raise ValueError("투영 보정 후 보호 외곽이 변했습니다.")
        q = candidate
        if checkpoints is not None:
            checkpoints[PROJECTED] = serialize([(head.world(q), f)])
    skin, faces, _ = socket.shell(q, np.zeros_like(q), f)
    parts = [(head.world(skin), faces)]
    for sign in (1, -1):
        globe, tri, _ = socket.globe(sign)
        parts.append((head.world(globe), tri))
    return pair, serialize(parts), views


def run(
    root,
    out,
    publish_review=False,
    mapped=None,
    temple_fill=False,
    temple_fair=False,
    temple_restore=False,
    eight_views=False,
):
    start = time.perf_counter()
    checkpoints = {}
    pair, blob, views = build(
        root,
        checkpoints=checkpoints,
        mapped=mapped,
        temple_fill=temple_fill,
        temple_fair=temple_fair,
        temple_restore=temple_restore,
    )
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
    for name, payload in checkpoints.items():
        (out / name).write_bytes(payload)
    (out / PAIR).write_bytes(pair)
    (out / stage.MODEL).write_bytes(blob)
    stats = draw(root, parts, views, out, eight_views=eight_views)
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


def draw(root, parts, views, out, *, eight_views=False):
    sheet = Image.new("RGB", (1242, 1242))
    all_views = Image.new("RGB", (414 * VIEW_COUNT, 1242)) if eight_views else None
    scores = {}
    with np.load(
        root
        / review.trial.INPUTS
        / review.trial.DEPTH
        / review.trial.head_sheet.ARCHIVE
    ) as data:
        for slot in range(VIEW_COUNT) if eight_views else review.VIEWS:
            rgb = data[review.trial.RGB][slot]
            ref = data[review.trial.MASK][slot].astype(bool)
            image = render(parts, views, slot)
            mask = image > 0
            scores[slot] = float((ref & mask).sum() / (ref | mask).sum())
            overlay = rgb.copy()
            overlay[mask & ~ref] = [245, 47, 74]
            overlay[ref & ~mask] = [28, 180, 246]
            for j, panel in enumerate((rgb, image, overlay)):
                tile = Image.fromarray(panel)
                if all_views is not None:
                    all_views.paste(tile, (414 * slot, 414 * j))
                if slot in review.VIEWS:
                    sheet.paste(tile, (414 * list(review.VIEWS).index(slot), 414 * j))
    if all_views is not None:
        all_views.save(out / EIGHT_CHART)
    sheet.crop((0, 414, 1242, 828)).save(out / SHADE)
    sheet.save(out / stage.CHART)
    print(scores, flush=True)
    if not eight_views:
        return {"iou": scores}
    return {
        "iou": {slot: scores[slot] for slot in review.VIEWS},
        "eightViewIou": scores,
        "meanEightViewIou": float(np.mean(list(scores.values()))),
    }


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
    patch = parser.add_mutually_exclusive_group()
    patch.add_argument("--temple-fair", action="store_true")
    patch.add_argument("--temple-restore", action="store_true")
    patch.add_argument("--temple-fill", action="store_true")
    parser.add_argument(
        "--eight-views", action="store_true", help="기본형 확인 후 8방향 비교 추가"
    )
    parser.add_argument("--mapped", type=Path)
    parser.add_argument("--publish-review", action="store_true")
    run(**vars(parser.parse_args()))
