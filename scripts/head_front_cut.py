"""정면 원화에서 양쪽에 공통인 폭을 추출해 깊이 방향으로 관통하는 절단체를 만든다."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import cv2
import numpy as np
from scipy.spatial import cKDTree

from scripts import head_front_mapping as mapping
from scripts import rebuild_front_head as fresh
from scripts.rebuild_front_head import geometry, review, stage, surface, topology


def outline(mask, views, slot=review.FRONT):
    origin, axes = review.camera(slot, views)
    contours, _ = cv2.findContours(
        mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    if len(contours) != 1:
        raise ValueError("정면 외곽 연결을 확인하세요.")
    xy = contours[0][:, 0, :].astype(float)
    return (xy - origin[:2]) / np.array(
        [axes[0, 2 if slot == review.SIDE else 0], axes[1, 1]]
    )


def cut(points, faces, profile, side=None):
    import manifold3d as md

    mesh = md.Mesh64(
        np.ascontiguousarray(points * 1000, dtype=np.float64),
        np.ascontiguousarray(faces, dtype=np.uint64),
    )
    shape = md.Manifold(mesh)
    section = md.CrossSection([profile]).offset(0.29, md.JoinType.Miter)
    envelope = (
        (section ^ section.mirror((1.0, 0.0))).extrude(600).translate((0, 0, -300))
    )
    if side is not None:
        side_volume = (
            md.CrossSection([side])
            .offset(0.28, md.JoinType.Miter)
            .extrude(600)
            .translate((0, 0, -300))
            .rotate((0, -90, 0))
        )
        shape = shape ^ side_volume
    result = (shape ^ envelope).simplify(0.012).trim_by_plane((1.0, 0.0, 0.0), 0.0)
    if result.is_empty() or result.status() != md.Error.NoError:
        raise ValueError(str(result.status()))
    output = result.to_mesh64()
    half = np.array(output.vert_properties[:, :3]) * 0.001
    triangles = np.array(output.tri_verts, dtype=int)
    return mirror_half(half, triangles)


def mirror_half(points, faces):
    """평면 절단 뚜껑을 제거하고 중심선만 정점을 공유한다."""
    center = abs(points[:, 0]) < 1e-9
    faces = faces[~center[faces].all(1)]
    keep, remap = np.unique(faces, return_inverse=True)
    half = points[keep].copy()
    faces = remap.reshape(-1, 3)
    center = center[keep]
    half[center, 0] = 0.0
    mirror = np.arange(len(half))
    mirror[~center] = len(half) + np.arange((~center).sum())
    return np.vstack([half, half[~center] * surface.REFLECTION]), np.vstack(
        [faces, mirror[faces[:, ::-1]]]
    )


MASK_KEY = "mask"
MAPPED_CHART = "mapped-silhouettes.png"
BEFORE = "before"
AFTER = "after"


def aligned_views(views):
    aligned = [dict(v) for v in views]
    aligned[review.REAR] = dict(
        views[0], slot=review.REAR, yaw=180.0, offsetX=-1 - views[0]["offsetX"]
    )
    aligned[review.SIDE].update(scale=views[0]["scale"], offsetY=views[0]["offsetY"])
    return aligned


def mapped_scores(parts, views, archive):
    """모델은 고정하고 정면 좌표계로 정합된 마스크에서 과잉과 누락을 측정한다."""
    aligned = aligned_views(views)
    sheet = fresh.Image.new("RGB", (1242, 414))
    scores = {}
    with np.load(archive) as data:
        for i, slot in enumerate(review.VIEWS):
            mask = data[f"{MASK_KEY}{slot}"]
            unsupported = 0
            if slot == review.REAR:
                target = data[f"{MASK_KEY}{review.FRONT}"]
                unsupported = int((target & ~mask).sum())
                mask = target
            current = fresh.render(parts, aligned, slot) > 0
            if slot == review.REAR:
                current = current[:, ::-1]
            image = np.full((*mask.shape, 3), 16, np.uint8)
            image[mask & current] = [155, 177, 182]
            image[mask & ~current] = [28, 180, 246]
            image[current & ~mask] = [245, 47, 74]
            sheet.paste(fresh.Image.fromarray(image), (414 * i, 0))
            scores[slot] = {
                "iou": float((mask & current).sum() / (mask | current).sum()),
                "unsupportedDepth": unsupported,
                "outside": int((current & ~mask).sum()),
                "missing": int((mask & ~current).sum()),
            }
    return scores, sheet


def run(root, source, mapped, out, publish_review=False):
    inputs = root / review.trial.INPUTS
    views = json.loads((inputs / review.trial.VIEWS).read_text())
    with np.load(mapped / mapping.ARCHIVE) as data:
        side = data[f"{MASK_KEY}{review.SIDE}"]
        ref = data[f"{MASK_KEY}{review.FRONT}"]
    with np.load(inputs / review.trial.DEPTH / review.trial.head_sheet.ARCHIVE) as data:
        if not np.array_equal(ref, data[review.trial.MASK][0].astype(bool)):
            raise ValueError("정면 원화와 매핑 불일치")
    model = geometry.parse_binary_model(
        (source / stage.MODEL).read_bytes(), readonly=True
    )
    parts = [surface.read_part(model, i)[2:4] for i in range(3)]
    points, faces = cut(
        *parts[0], outline(ref, views), outline(side, aligned_views(views), review.SIDE)
    )
    blob = fresh.serialize([(points, faces), *parts[1:]])
    saved = geometry.parse_binary_model(blob, readonly=True)
    candidate = [surface.read_part(saved, i)[2:4] for i in range(3)]
    p, f = candidate[0]
    print(len(p), len(f), flush=True)
    stats = {
        "mappingHash": hashlib.sha256(
            (mapped / mapping.ARCHIVE).read_bytes()
        ).hexdigest()
    }
    for name, mesh in [(BEFORE, parts), (AFTER, candidate)]:
        valid = fresh.render(mesh, views, 0) > 0
        stats[name] = [int((valid & ~ref).sum()), int((ref & ~valid).sum())]
    stats["symmetryMm"] = float(
        cKDTree(p).query(p * surface.REFLECTION)[0].max() * 1000
    )
    _, counts, wrong = surface.edge_table(f)
    stats["closed"] = bool(not wrong and np.all(counts == 2))
    print(stats, flush=True)
    stats["selfIntersections"] = topology.self_intersections(p, f)["count"]
    print(stats, flush=True)
    if (
        not stats["closed"]
        or stats["selfIntersections"]
        or stats["symmetryMm"] > 1e-4
        or stats[AFTER][0]
    ):
        raise ValueError("절단 후 위상·대칭·정면 외곽 검사 실패")
    stats.update(
        source=source.name,
        mappingSource=mapped.name,
        viewsHash=hashlib.sha256(
            (inputs / review.trial.VIEWS).read_bytes()
        ).hexdigest(),
    )
    out.mkdir(exist_ok=False)
    shutil.copyfile(mapped / mapping.ARCHIVE, out / mapping.ARCHIVE)
    stats["mapped"], sheet = mapped_scores(candidate, views, out / mapping.ARCHIVE)
    if any(v["outside"] for v in stats["mapped"].values()):
        raise ValueError("매핑된 실루엣 바깥으로 나온 영역이 있습니다.")
    stats["eyeClearanceMm"] = [
        fresh.socket.rotation_clearance(
            p,
            f,
            candidate[i][0],
            fresh.head.world(fresh.socket.EYE_CENTER * [sign, 1, 1]),
        )
        * 1000
        for i, sign in [(1, 1), (2, -1)]
    ]
    if min(stats["eyeClearanceMm"]) <= 0:
        raise ValueError("안구 간섭")
    sheet.save(out / MAPPED_CHART)
    shutil.copyfile(mapped / mapping.REPORT, out / mapping.REPORT)
    (out / stage.MODEL).write_bytes(blob)
    stats.update(fresh.draw(root, candidate, views, out))
    (out / stage.METRICS).write_text(json.dumps(stats, indent=2))
    if publish_review:
        scores = {slot: {"iou": iou} for slot, iou in stats["iou"].items()}
        stage.register(
            root,
            out,
            scores,
            label="신규 두상 · 기본 실루엣 절단",
            images={stage.work.EVIDENCE: MAPPED_CHART, stage.work.SHADED: fresh.SHADE},
            integrated=True,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "mapped", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--publish-review", action="store_true")
    run(**vars(parser.parse_args()))
