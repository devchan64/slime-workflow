"""r27.1 정면 일치 픽셀을 보호하며 측면 실루엣에 맞춘 대칭 검수본을 만든다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import (
    distance_transform_edt,
    gaussian_filter,
    gaussian_filter1d,
    map_coordinates,
)
from scipy.spatial import cKDTree

from scripts import head_ear_depth_cache as cache
from scripts.head_front_ear_fit import check_front, signed_distance

ear = cache.ear
fresh = ear.fresh
smooth = fresh.head.smooth
FRONT = ear.review.FRONT
SIDE = ear.review.SIDE
SCALES = (5, 3, 2, 1.5)
REFLECTION = np.array([-1, 1, 1])


def regressions(reference, before, after):
    """전체 점수가 상승해도 기존 일치 픽셀이 사라지면 별도로 검출한다."""
    return (reference == before) & (reference != after)


def contour_step(
    points, mask, target, camera, mirror, limit, sigma, gain, protect=False
):
    origin, axes = camera
    x, y, _ = (points * 1000 @ axes.T + origin).T
    uv = [y, x]
    goal = gaussian_filter(signed_distance(target), sigma)
    current = gaussian_filter(signed_distance(mask), sigma)
    dy, dx = np.gradient(goal + current)
    norm = np.maximum(1, np.hypot(dx, dy))
    weight = smooth((28 - abs(map_coordinates(current, uv, order=1))) / 18)
    delta = np.zeros_like(points)
    for axis, direction in ((1, dy), (2, dx)):
        error = map_coordinates((current - goal) * direction / norm, uv, order=1)
        delta[:, axis] = weight * error * gain * 0.001 / axes[2 - axis, axis]
    # 정수리와 목 하단은 정면 검사를 거쳐 높이를 조정한다.
    delta[:, 1] *= np.maximum(
        smooth(limit / 10), smooth((60 - y) / 25) + smooth((y - 355) / 22)
    )
    delta = (delta + delta[mirror] * REFLECTION) / 2
    result = (points + delta).astype("f").astype(float)
    if protect:
        result[:, 1] = points[:, 1] + (result[:, 1] - points[:, 1]) * smooth(
            (limit * 1.55 - 1) / 12
        )
    return result.astype("f").astype(float)


def lower_edge(mask):
    return np.where(mask.any(0), len(mask) - 1 - mask[::-1].argmax(0), -1)


def neck_step(points, mask, data, views, mirror, gain):
    """측면 목 하단에서 부족한 길이만 정면 하단의 여유 안에서 늘린다."""
    origin, axes = ear.review.camera(SIDE, views)
    x, y, _ = (points * 1000 @ axes.T + origin).T
    center, basis = ear.review.camera(FRONT, views)
    u, w, _ = (points * 1000 @ basis.T + center).T
    columns = np.arange(mask.shape[1])
    room = np.interp(u, columns, lower_edge(data["mask0"])) - w
    room = np.minimum(room, room[mirror])
    difference = gaussian_filter1d(
        (lower_edge(data["mask2"]) - lower_edge(mask)).astype(float), 2
    )
    shift = np.minimum(
        np.maximum(room - 0.1, 0),
        gain * np.maximum(0, np.interp(x, columns, difference)),
    )
    shift *= smooth((y - 365) / 16) * smooth((x - 112) / 15) * smooth((249 - x) / 15)
    result = points.copy()
    result[:, 1] += (shift + shift[mirror]) * 0.0005 / axes[1, 1]
    return result.astype("f").astype(float)


def fit(points, faces, views, data, mirror):
    def render(vertices, slot):
        return ear.render(vertices, faces, views, slot)[1]

    origin, axes = ear.review.camera(FRONT, views)
    coords = (points * 1000 @ axes.T + origin)[:, [1, 0]].T
    gap = map_coordinates(distance_transform_edt(data["visible0"]), coords, order=1)
    limit = np.maximum(np.minimum(gap, gap[mirror]) - 2, 0) / 1.55
    camera = ear.review.camera(SIDE, views)
    q = points.copy()
    for sigma in SCALES:
        q = contour_step(
            q, render(q, SIDE), data["mask2"], camera, mirror, limit, sigma, 0.75
        )
    for _ in range(6):
        bad = np.argwhere(
            regressions(data["mask0"], data["visible0"], render(q, FRONT))
        )
        if not len(bad):
            break
        dist = cKDTree(bad).query(coords.T)[0]
        fade = smooth((np.minimum(dist, dist[mirror]) - 1.5) / 6)
        q[:, 1] = points[:, 1] + (q[:, 1] - points[:, 1]) * fade
        q = q.astype("f").astype(float)
    q = contour_step(
        q, render(q, SIDE), data["mask2"], camera, mirror, limit, 3, 0.52, True
    )
    for gain in (1, 0.8):
        q = neck_step(q, render(q, SIDE), data, views, mirror, gain)
    return q


def run(root, source, folder, out):
    data = cache.load(root, source, folder)
    trial = cache.trial
    with np.load(root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE) as raw:
        check_front(
            data,
            raw[trial.RGB][FRONT, :, :, :3],
            raw[trial.MASK][FRONT].astype(bool),
            raw[trial.head_sheet.DEPTHS][FRONT],
        )
    cameras = json.loads((root / trial.INPUTS / trial.VIEWS).read_text())
    views = ear.cut.aligned_views(cameras)
    model = fresh.geometry.parse_binary_model(
        (source / ear.stage.MODEL).read_bytes(), readonly=True
    )
    parts = [
        fresh.surface.read_part(model, i)[2:4]
        for i in range(len(list(model.collect_mesh_parts())))
    ]
    if len(parts) != 3:
        raise ValueError("기본 두상과 두 안구만 지원합니다.")
    points, faces = parts[0]
    distance, mirror = cKDTree(points).query(points * REFLECTION)
    if distance.max() > 1e-7 or not np.array_equal(
        mirror[mirror], np.arange(len(points))
    ):
        raise ValueError("대칭 정점 대응을 확인하세요.")
    q = fit(points, faces, views, data, mirror)
    blob = fresh.serialize([(q, faces), *parts[1:]])
    saved = fresh.geometry.parse_binary_model(blob, readonly=True)
    parts = [fresh.surface.read_part(saved, i)[2:4] for i in range(3)]
    q, faces = parts[0]
    stats = {
        "parent": source.name,
        "parentHash": cache.digest(source / ear.stage.MODEL),
        "cache": cache.digest(folder / cache.ARCHIVE),
        "views": {},
    }
    for slot in ear.SLOTS:
        m = ear.render(q, faces, views, slot)[1]
        ref = data[f"mask{slot}"]
        old = data[f"visible{slot}"]
        bad = int(regressions(ref, old, m).sum())
        if slot != SIDE and bad:
            raise ValueError("정면 또는 반전 후면 퇴행")
        stats["views"][slot] = {
            "before": int((ref != old).sum()),
            "after": int((ref != m).sum()),
            "newErrors": bad,
            "iou": float((m & ref).sum() / (m | ref).sum()),
        }
        if slot == SIDE:
            stats["jaw"] = [int((t != ref)[310:365, 210:350].sum()) for t in (old, m)]
    stats["symmetry"] = float(abs(q - q[mirror] * REFLECTION).max())
    stats["hits"] = fresh.topology.self_intersections(q, faces)["count"]
    if stats["hits"] or stats["symmetry"] > 1e-7:
        raise ValueError("교차 또는 대칭 오류")
    out.mkdir(exist_ok=False)
    (out / ear.stage.MODEL).write_bytes(blob)
    stats.update(fresh.draw(root, parts, cameras, out))
    (out / ear.stage.METRICS).write_text(json.dumps(stats, indent=2))
    print(stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "folder", "out"):
        parser.add_argument(arg, type=Path)
    run(**vars(parser.parse_args()))
