"""세 시점에서 보이는 입술의 공통 색 차이를 좌우 대칭 정점색에 반영한다."""

import argparse
import hashlib
from pathlib import Path

import numpy as np
from PIL import Image

from scripts import head_lip_review as review
from scripts import head_lip_volume as lip
from scripts.head_lip_review import material, muzzle

SOURCE_HASH = "5a02378ccc70a39f2b9f06ba9d564c424a098ecf856624d8b287fd750b1087c9"
GAMMA = 2.2


def observations(mesh, views, slot, x, ref, indices):
    """가시 삼각형에서만 색 오차를 모은다. 어두운 음영의 역보정은 제한한다."""
    p, f, *_ = mesh
    origin, axes = material.blink.ear.review.camera(slot, views)
    left = x - review.WIDTH // 2
    window = left, review.TOP, review.ZOOM
    screen = p @ axes.T + origin
    screen[:, :2] = material.zoom_pixels(screen[:, :2], *window)
    ids, weights = lip.appearance.visible_triangle_samples(screen, f)
    crop = np.s_[: review.HEIGHT * review.ZOOM, : review.WIDTH * review.ZOOM]
    ids = ids[crop]
    visible = np.zeros(len(p), bool)
    visible[indices] = True
    keep = (ids >= 0) & visible[f[ids]].all(2)
    gray, tinted, *_ = material.render(mesh, views, slot, window=window)
    region = ref[review.TOP : review.TOP + review.HEIGHT, left : left + review.WIDTH]
    rgb = np.asarray(Image.fromarray(region).resize(ids.shape[::-1]), float)
    actual = tinted[crop][keep].astype(float)
    desired = rgb[keep]
    # 빨강 채널의 조명 차이를 분리해 녹색과 파랑만 과하게 밝아지지 않게 한다.
    red_gap = desired[:, :1] - actual[:, :1]
    ratio = actual[:, :1] / np.maximum(desired[:, :1], 1)
    relative = desired * np.clip(ratio, 0.4, 1.5) - actual + np.clip(red_gap, -8, 8)
    residual = 0.7 * relative + 0.3 * (desired - actual - red_gap)
    gain = 0.45 + 0.6 * gray[crop][keep, 0] / 225
    diff = np.clip(residual / np.maximum(gain[:, None], 0.78), -42, 42)
    corners = f[ids[keep]].ravel()
    w = weights[crop][keep].ravel()
    sums = np.bincount(corners, weights=w, minlength=len(p))[indices]
    values = np.stack(
        [
            np.bincount(corners, weights=w * np.repeat(channel, 3), minlength=len(p))[
                indices
            ]
            for channel in diff.T
        ],
        axis=-1,
    )
    return values, sums


def consensus(points, upper, observed):
    """같은 입술, 같은 루프에서 가로 거리가 가까운 좌우 표본만 함께 평활한다."""
    h = abs(points[:, :, 0]) * 1000
    dist = h[:, :, None] - h[:, None, :]
    kernel = np.exp(-0.5 * (dist / 1.8) ** 2) * (upper[:, None] == upper[None, :])
    estimates = []
    for values, sums in observed:
        weight = kernel @ sums[..., None]
        estimates.append(
            np.divide(
                kernel @ values,
                weight,
                out=np.full_like(values, np.nan),
                where=weight >= 1,
            )
        )
    # 최소 두 시점이 같은 방향의 보정을 지지해야 한다.
    raw = np.stack(estimates)
    agreed = (np.sum(raw > 0, axis=0) >= 2) | (np.sum(raw < 0, axis=0) >= 2)
    return np.where(agreed, np.median(np.nan_to_num(raw), axis=0), 0)


def build(data, root, camera, strength):
    if hashlib.sha256(data).hexdigest() != SOURCE_HASH or not 0 <= strength <= 1:
        raise ValueError("r27.234 원본과 0~1 강도가 필요합니다.")
    trial = material.blink.ear.review.trial
    views = material.blink.ear.inputs(root, camera)[0]
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        refs = archive[trial.RGB]
    model = lip.geometry.parse_binary_model(data)
    mesh = material.assemble(model)
    _, prim, p, _, _ = lip.surface.read_part(model, 0)
    grid = np.arange(lip.eyes.LID_END, len(p) - 1).reshape(
        lip.RINGS + len(lip.replay_mouth.SECTIONS), 114
    )[: lip.RINGS]
    observed = [
        observations(mesh, views, slot, x, refs[slot], grid)
        for slot, x in muzzle.MOUTH_CROPS
    ]
    adjustment = consensus(p[grid], p[grid[0], 1] * 1000 > lip.CENTER, observed)
    field = lip.appearance.VERTEX_COLOR_FIELD
    attrs = prim[lip.display_glb.ATTRIBUTES]
    colors = model.read_accessor_values(attrs[field]).copy()
    rows = grid[1:-1]
    fade = np.minimum(
        1, np.minimum(np.arange(1, len(rows) + 1), np.arange(len(rows), 0, -1)) / 2
    )
    corrected = (
        colors[rows] ** (1 / GAMMA)
        + strength * fade[:, None, None] * adjustment[1:-1] / 255
    )
    colors[rows] = np.clip(corrected, 0, 1) ** GAMMA
    attrs[field] = model.append_accessor_values(colors, lip.geometry.GLB_VECTOR_FORMAT)
    return lip.display_glb.compact_model(model)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "camera", "source", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--strength", type=float, default=0.65)
    args = parser.parse_args()
    blob = build(
        (args.source / lip.MODEL).read_bytes(), args.root, args.camera, args.strength
    )
    args.out.mkdir()
    (args.out / lip.MODEL).write_bytes(blob)
