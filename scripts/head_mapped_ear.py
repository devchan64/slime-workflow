"""고정 매핑에서 가시 귀의 상대 깊이 잔차를 계산해 좌우 대칭으로 조형한다."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import (
    binary_erosion,
    distance_transform_edt,
    gaussian_filter,
    map_coordinates,
)
from scipy.spatial import cKDTree

from scripts import ear_rear_levels as levels
from scripts import ear_rear_refine as refine
from scripts import head_front_cut as cut
from scripts.head_front_cut import (
    fresh,
    geometry,
    mapping,
    review,
    stage,
    surface,
    topology,
)

DETAIL = "ear-mapped.png"
MAPPING_HASH = "mappingHash"
DEPTH_KEY = "depth"
SILHOUETTE_DIFF = "silhouetteChangedPixels"
VIEWS_HASH = "viewsHash"
SLOTS = (review.FRONT, review.REAR, review.SIDE)
WINDOW = np.s_[156:280, 110:210]


def inputs(root, source):
    archive = source / mapping.ARCHIVE
    cameras = root / review.trial.INPUTS / review.trial.VIEWS
    stats = json.loads((source / stage.METRICS).read_text())
    for path, key in ((archive, MAPPING_HASH), (cameras, VIEWS_HASH)):
        if hashlib.sha256(path.read_bytes()).hexdigest() != stats[key]:
            raise ValueError("매핑 또는 카메라 변경")
    return json.loads(cameras.read_text()), archive, stats


def region(slot, mask):
    y, x = np.indices(mask.shape)
    if slot == review.SIDE:
        h, l, r = review.ANCHORS.T
        rows = np.linspace(171, 268, len(np.arange(h.min(), h.max() + 1)))
        sy = np.interp(y, rows, np.arange(h.min(), h.max() + 1))
        return (
            (x > np.interp(sy, h, l) + 2)
            & (x < np.interp(sy, h, r) - 2)
            & (y > 173)
            & (y < 266)
        )
    return (
        mask
        & (y > 173)
        & (y < 266)
        & (x < np.interp(y, [173, 205, 245, 266], [86, 95, 103, 109]))
    )


def render(p, f, views, slot):
    depth, mask = review.projected(p * 1000, f, views, slot, (414, 414))
    if slot == review.REAR:
        return depth[:, ::-1], mask[:, ::-1]
    return depth, mask


def compare(ref, depth, common):
    inner = binary_erosion(common, iterations=2)

    def errors(a, b):
        corr = float(np.corrcoef(a[inner], b[inner])[0, 1])
        distance = refine.score(levels.levels(a, inner)[1], levels.levels(b, inner)[1])
        return [distance, corr]

    return [
        errors(ref, depth),
        errors(review.relief(ref, common), review.relief(depth, common)),
    ]


def move(p, f, views, ref, mask, gain):
    slot = review.SIDE
    origin, axes = review.camera(slot, views)
    actual, valid = render(p, f, views, slot)
    area = region(slot, mask) & valid & mask
    inner = binary_erosion(area, iterations=2)
    a, b = [review.relief(field, area) for field in (ref, actual)]
    delta = a * np.std(b[inner]) / np.std(a[inner]) - b
    field = gaussian_filter(np.where(area, np.clip(delta, -3.0, 3.0), 0), 2)
    mirrored = p.copy()
    mirrored[:, 0] = -abs(p[:, 0])
    screen = mirrored * 1000 @ axes.T + origin
    coords = screen[:, 1::-1].T

    def sample(values):
        return map_coordinates(values, coords, order=1)

    shift = sample(field) * gain
    visible = sample(actual) - screen[:, 2]
    shift *= fresh.head.smooth((30 - visible) / 27)
    shift *= fresh.head.smooth((abs(p[:, 0]) * 1000 - 56) / 10)
    front_origin, front_axes = review.camera(review.FRONT, views)
    front = mirrored * 1000 @ front_axes.T + front_origin
    _, front_mask = render(p, f, views, review.FRONT)
    edge = front_mask.argmax(1)
    distance = front[:, 0] - np.interp(front[:, 1], np.arange(len(edge)), edge)
    shift *= fresh.head.smooth((distance - 2) / 10)
    clearance = map_coordinates(
        distance_transform_edt(front_mask), front[:, 1::-1].T, order=1
    )
    shift *= fresh.head.smooth((clearance - 3) / 7)
    result = p.copy()
    result[:, 0] += np.sign(p[:, 0]) * shift * 0.001
    return result


def run(root, source, out, gain, publish_review):
    views, archive, prior = inputs(root, source)
    aligned = cut.aligned_views(views)
    model = geometry.parse_binary_model(
        (source / stage.MODEL).read_bytes(), readonly=True
    )
    parts = [surface.read_part(model, i)[2:4] for i in range(3)]
    p, f = parts[0]
    with np.load(archive) as data:
        q = move(
            p,
            f,
            aligned,
            data[f"{DEPTH_KEY}{review.SIDE}"],
            data[f"{cut.MASK_KEY}{review.SIDE}"],
            gain,
        )
        blob = fresh.serialize([(q, f), *parts[1:]])
        saved = geometry.parse_binary_model(blob, readonly=True)
        result = [surface.read_part(saved, i)[2:4] for i in range(3)]
        q = result[0][0]
        stats = {k: prior[k] for k in (MAPPING_HASH, VIEWS_HASH)}
        stats.update(
            gain=gain,
            source=source.name,
            maxShiftMm=float(abs(q - p).max() * 1000),
            symmetryMm=float(cKDTree(q).query(q * surface.REFLECTION)[0].max() * 1000),
        )
        scores = {}
        stats[SILHOUETTE_DIFF] = {}
        for slot in SLOTS:
            ref = data[f"{DEPTH_KEY}{slot}"]
            mask = data[f"{cut.MASK_KEY}{slot}"]
            before, visible = render(p, f, aligned, slot)
            after, valid = render(q, f, aligned, slot)
            stats[SILHOUETTE_DIFF][slot] = int(np.count_nonzero(visible != valid))
            if stats[SILHOUETTE_DIFF][slot]:
                raise ValueError("기존 매핑의 투영 외곽이 바뀌었습니다.")
            common = region(slot, mask) & mask & visible & valid
            scores[slot] = [compare(ref, d, common) for d in (before, after)]
            if slot == review.SIDE:
                sheet = chart((ref, before, after), common)
    stats["contours"] = scores
    print(stats, flush=True)
    stats["selfIntersections"] = topology.self_intersections(q, f)["count"]
    stats["mapped"], overlay = cut.mapped_scores(result, views, archive)
    print(stats["selfIntersections"], stats["mapped"], flush=True)
    if (
        stats["selfIntersections"]
        or stats["symmetryMm"] > 1e-4
        or any(v["outside"] for v in stats["mapped"].values())
    ):
        raise ValueError("교차·대칭·실루엣 확인")
    out.mkdir(exist_ok=False)
    for name in (mapping.ARCHIVE, mapping.REPORT):
        shutil.copyfile(source / name, out / name)
    (out / stage.MODEL).write_bytes(blob)
    overlay.save(out / cut.MAPPED_CHART)
    sheet.save(out / DETAIL)
    stats.update(fresh.draw(root, result, views, out))
    (out / stage.METRICS).write_text(json.dumps(stats, indent=2, allow_nan=False))
    if publish_review:
        stage.register(
            root,
            out,
            {s: {"iou": v} for s, v in stats["iou"].items()},
            label="정면 매핑 · 귀 측면 조형",
            images={
                stage.work.EVIDENCE: cut.MAPPED_CHART,
                stage.work.EAR_VOLUME: DETAIL,
                stage.work.SHADED: fresh.SHADE,
            },
            integrated=True,
        )


def chart(fields, common):
    canvas = Image.new("RGB", (900, 412), "#172132")
    pen = ImageDraw.Draw(canvas)
    inner = binary_erosion(common, iterations=2)
    for i, (field, label) in enumerate(
        zip(fields, ("Reference", "Before", "After"), strict=True)
    ):
        value, traces = levels.levels(review.relief(field, common), inner)
        tone = np.where(common, np.clip(40 + value * 165, 0, 255), 16).astype(np.uint8)
        rgb = np.repeat(tone[:, :, None], 3, axis=2)
        for j, line in enumerate(traces):
            rgb[line] = (255, 201, 75) if j == 4 else (75, 221, 223)
        canvas.paste(Image.fromarray(rgb[WINDOW]).resize((300, 372)), (300 * i, 40))
        pen.text((300 * i + 12, 12), label, fill="white")
    return canvas


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--gain", type=float, default=0.7)
    parser.add_argument("--publish-review", action="store_true")
    run(**vars(parser.parse_args()))
