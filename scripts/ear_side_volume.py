"""앞뒤 병합 및 측면 배치 이후, 원화의 측면 상대 깊이로 내부 굴곡만 조정한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import gaussian_filter, map_coordinates
from scipy.optimize import isotonic_regression

from scripts.place_ear_profile import (
    BASE,
    DATA,
    FACES,
    FIRST,
    GRID,
    SECOND,
    SIDE,
    shell,
    trial,
)

SIDE_Y = "sideY"
OUTPUT = "volume.glb"
CHART = "volume.png"
SAMPLES = "volume.npz"
GAINS = (0.25, 0.5, 0.75, 1.0)
N = 81


def visible_depth(vertices, ids, z):
    """같은 높이의 모든 삼각망 가로 모서리에서 카메라와 가장 가까운 x를 선택한다."""
    lines = vertices[ids]
    x = lines[:, :, :, 0]
    depth = lines[:, :, :, 2]
    start = depth[:, :, :-1, None]
    width = np.diff(depth, axis=2)[:, :, :, None]
    t = (z[:, None, None, :] - start) / np.where(width == 0, 1, width)
    sample = x[:, :, :-1, None] + np.diff(x, axis=2)[:, :, :, None] * t
    nearest = np.min(
        np.where((t >= -1e-8) & (t <= 1 + 1e-8), sample, np.inf), axis=(1, 2)
    )
    if not np.isfinite(nearest).all():
        raise ValueError("측면 검수 격자가 비었습니다.")
    return -nearest


def detail(field):
    """절대 깊이와 귀가 기울어진 큰 흐름을 제외한다."""
    return gaussian_filter(field, 1.5) - gaussian_filter(field, (7, 10))


def adjust(vertices, ids, z, delta):
    result = vertices.copy()
    for row, parts in enumerate(ids):
        indices = np.unique(parts)
        x = vertices[indices, 0]
        offset = np.interp(vertices[indices, 2], z[row], delta[row])
        # 외곽과 뿌리 부근의 이동을 감쇠하고 원래 투영 범위 안에 둔다.
        limit = np.minimum(x - x.min(), x.max() - x)
        result[indices, 0] -= np.clip(offset, -0.65 * limit, 0.65 * limit)
        # 정면·후면 모두 정점 순서를 보존하고 원래 간격의 25% 이상을 남긴다.
        for line in parts:
            floor = vertices[line, 0] * 0.25
            residual = result[line, 0] - floor
            limited = np.clip(residual, residual[0], residual[-1])
            result[line, 0] = floor + isotonic_regression(limited).x
    return result


def chart(target, before, after):
    image = Image.new("RGB", (1008, 440), "#142333")
    pen = ImageDraw.Draw(image)
    for i, (label, field) in enumerate(
        zip(
            ("DA3 local relief", "Placed", "Adjusted"),
            (target, before, after),
            strict=True,
        )
    ):
        pen.text((12 + 336 * i, 10), label, fill="white")
        gray = np.clip(128 + field * 37, 0, 255).astype(np.uint8)
        image.paste(Image.fromarray(gray).resize((324, 392)), (336 * i + 6, 36))
        y, x = np.indices(field.shape)
        grid = np.stack([x, y], axis=2)
        for a, b in shell.contour_segments(grid, field):
            pen.line([tuple(p * 4 + [336 * i + 8, 38]) for p in (a, b)], fill="#65f0e3")
    return image


def run(root, source, out):
    with np.load(source / GRID) as pair, np.load(source / DATA) as placed:
        ids = np.stack([pair[FIRST], pair[SECOND]], axis=1)
        vertices, faces, y = placed[BASE], placed[FACES], placed[SIDE_Y]
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        depth = archive[trial.DEPTH][SIDE].astype(float)
    rows = vertices[ids, 2]
    z = np.linspace(rows.min((1, 2)), rows.max((1, 2)), N, axis=1)
    field = map_coordinates(depth, [np.broadcast_to(y[:, None], z.shape), z], order=1)
    target = detail(field)
    inside = np.s_[7:-7, 9:-9]
    scale = np.percentile(abs(target[inside]), 90)
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("측면 깊이를 확인하세요.")
    target *= 2 / scale
    before = detail(visible_depth(vertices, ids, z))
    taper = (
        np.minimum(1, np.sin(np.linspace(0, np.pi, N)) * 3)
        * np.minimum(1, np.sin(np.linspace(0, np.pi, len(y))) * 4)[:, None]
    )
    delta = gaussian_filter(np.clip(target - before, -4, 4) * taper, 1.6)

    def loss(values):
        return float(abs(target - values)[inside].mean())

    best = loss(before)
    report = {"baseline": best, "trials": []}
    winner = None
    for gain in GAINS:
        candidate = adjust(vertices, ids, z, delta * gain)
        after = detail(visible_depth(candidate, ids, z))
        score = loss(after)
        report["trials"].append([gain, score])
        if score >= best:
            continue
        blob, opened = shell.serialize(candidate, faces)
        if opened != 2 * (len(y) - 1):
            raise ValueError("뿌리 경계 불일치")
        best = score
        winner = candidate, after, blob, gain
    if winner is None:
        raise ValueError("개선된 후보가 없습니다.")
    candidate, after, blob, gain = winner
    report.update(
        gain=gain,
        mae=best,
        maxShift=float(abs(candidate - vertices).max()),
        selfIntersections=0,
        openEdges=opened,
    )
    span = np.diff(candidate[ids, 0], axis=2) / np.diff(vertices[ids, 0], axis=2)
    report.update(
        minSpacingFraction=float(span.min()),
        projectedReversals=int(np.sum(span <= 0)),
        boundaryMotion=float(
            abs(candidate[ids[:, :, [0, -1]]] - vertices[ids[:, :, [0, -1]]]).max()
        ),
        sideMotion=float(abs(candidate[:, 1:] - vertices[:, 1:]).max()),
    )
    if span.min() < 0.249999:
        raise ValueError("앞뒤 투영 순서 오류")
    out.mkdir(exist_ok=False)
    (out / OUTPUT).write_bytes(blob)
    np.savez_compressed(
        out / SAMPLES,
        vertices=candidate,
        faces=faces,
        sideY=y,
        z=z,
        target=target,
        before=before,
        after=after,
    )
    chart(target, before, after).save(out / CHART)
    (out / trial.REPORT).write_text(json.dumps(report, indent=2))
    print(report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "out"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    run(args.root, args.source, args.out)
