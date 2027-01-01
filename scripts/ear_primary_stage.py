"""절개 두상과 독립된 양쪽 귀를 정면·후면·측면에서 같은 카메라로 검수한다."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import cKDTree

from scripts import ear_primary_review as review
from scripts import stage_ear_placement as stage
from workflow.domains.modeling_studio import (
    ear_seam,
    geometry,
    modeling,
    surface,
    topology,
)
from workflow.domains.modeling_studio import work_review as work

CUT = "ear-cut-r27.136"
MODEL = "model.glb"
CHART = "comparison.png"
METRICS = "placement.json"
COLOR = [0.82, 0.60, 0.43, 1.0]
NAMES = (ear_seam.SIDES[-1], ear_seam.SIDES[1])
KEY_PREFIX = "ear-primary-"
REVISION_PREFIX = "comparison-"


def head_model(root):
    blob = work.read_asset(root, work.entries(root)[CUT], work.MODEL)
    if hashlib.sha256(blob).hexdigest() != stage.ear_rejoin.CUT_HASH:
        raise ValueError("절개본 해시 오류")
    return geometry.parse_binary_model(blob)


def assemble(model, points, faces):
    if np.max(points[:, 0]) >= 0:
        raise ValueError("정면 왼쪽 귀 좌표가 필요합니다.")
    for name, p, f in zip(
        NAMES,
        (points, points * surface.REFLECTION),
        (faces, faces[:, ::-1]),
        strict=True,
    ):
        modeling.append_mesh_geometry(model, name, p, f, COLOR)
    return model.serialize_binary_model()


def inspect(blob):
    saved = geometry.parse_binary_model(blob, readonly=True)
    n = len(list(saved.collect_mesh_parts()))
    head, left, right = [surface.read_part(saved, i)[2:4] for i in (0, n - 2, n - 1)]
    separation = cKDTree(stage.rim(*head)).query(stage.rim(*left))[0] * 1000
    metrics = {
        "symmetryMm": float(abs(left[0] * surface.REFLECTION - right[0]).max() * 1000),
        "rootGapMm": np.percentile(separation, [5, 50, 95]).tolist(),
        "intersections": [
            [topology.self_intersections(p, f)["count"], ear_seam.seam_hits(head, p, f)]
            for p, f in (left, right)
        ],
    }
    return head, left, right, metrics


def compare(root, views, parts):
    panel = Image.new("RGB", (900, 440), "#132433")
    pen = ImageDraw.Draw(panel)
    scores = {}
    edges, counts, _ = surface.edge_table(parts[0][1])
    rim = edges[counts == 1]
    rim = rim[(parts[0][0][rim, 0] < 0).all(1)]
    with np.load(
        root
        / review.trial.INPUTS
        / review.trial.DEPTH
        / review.trial.head_sheet.ARCHIVE
    ) as archive:
        for i, (slot, (label, start)) in enumerate(review.VIEWS.items()):
            mask = archive[review.trial.MASK][slot].astype(bool)
            rgb = archive[review.trial.RGB][slot]
            frames = [
                review.projected(p * 1000, f, views, slot, mask.shape) for p, f in parts
            ]
            depths = np.stack([np.where(m, d, -np.inf) for d, m in frames])
            valid = np.isfinite(depths.max(0))
            ear = valid & (depths.argmax(0) == 1)
            union = mask | valid
            scores[slot] = {
                "iou": float((mask & valid).sum() / union.sum()),
                "visiblePixels": int(ear.sum()),
                "earPixels": int(frames[1][1].sum()),
            }
            overlay = rgb.copy()
            overlay[ear] = 0.6 * overlay[ear] + 0.4 * np.array([0, 204, 209])
            overlay[ear & ~review.binary_erosion(ear)] = [12, 122, 238]
            overlay[valid & ~mask] = [255, 77, 92]
            overlay[mask & ~valid] = [240, 210, 25]
            origin, axes = review.camera(slot, views)
            segments = np.rint(
                (parts[0][0][rim] * 1000 @ axes.T + origin)[:, :, :2]
            ).astype(np.int32)
            cv2.polylines(overlay, list(segments), False, (166, 50, 230), 1)
            scores[slot]["crownDeltaPx"] = int(
                np.flatnonzero(valid.any(1))[0] - np.flatnonzero(mask.any(1))[0]
            )
            if slot == review.REAR:
                overlay = overlay[:, ::-1]
            panel.paste(
                Image.fromarray(overlay[150:282, start : start + 100]).resize(
                    (300, 396)
                ),
                (300 * i, 38),
            )
            pen.text((300 * i + 10, 12), label, fill="white")
    return panel, scores


def register(root, out, scores, *, label="귀 독립 배치", images=None, integrated=False):
    revision = out.name.removeprefix(REVISION_PREFIX)
    key = KEY_PREFIX + revision

    def asset(name):
        path = out / name
        return {
            "path": str(path.relative_to(root)),
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }

    record = {
        "label": f"{label} · 기본 3방향만 · {revision}"
        if integrated
        else f"{label} · 기본 3방향만 · 미접합 · {revision}",
        "meanIoU": float(np.mean([v["iou"] for v in scores.values()])),
        work.MODEL: asset(MODEL),
        work.COMPARISON: asset(CHART),
        "slots": list(scores),
    }
    for kind, name in (images or {}).items():
        if kind not in work.OPTIONAL_IMAGES:
            raise ValueError("검수 이미지 종류 오류")
        record[kind] = asset(name)
    work.register(root, {key: record})
    checked = work.load(root, key)
    if checked["sourceHash"] != record[work.MODEL]["sha256"]:
        raise ValueError("검수본 해시 오류")
    print(key, checked["meanIoU"])


def run(root, candidate, out, publish_review):
    views = json.loads((root / review.trial.INPUTS / review.trial.VIEWS).read_text())
    with np.load(candidate / review.SAMPLES) as data:
        points = review.world(data[review.BASE], views) * 0.001
        faces = data[review.FACES]
    blob = assemble(head_model(root), points, faces)
    head, left, right, metrics = inspect(blob)
    print(metrics, flush=True)
    sheet, scores = compare(root, views, (head, left, right))
    metrics["views"] = scores
    print(scores)
    if metrics["symmetryMm"] > 1e-4 or np.any(metrics["intersections"]):
        raise ValueError("귀 배치 교차 또는 대칭 오류")
    metrics["source"] = candidate.name
    out.mkdir(exist_ok=False)
    (out / MODEL).write_bytes(blob)
    sheet.save(out / CHART)
    (out / METRICS).write_text(json.dumps(metrics, indent=2))

    if publish_review:
        register(root, out, scores)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "candidate", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--publish-review", action="store_true")
    run(**vars(parser.parse_args()))
