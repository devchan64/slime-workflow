"""외곽 대응점에서 시작해 이륜과 귀 뒷면을 새 단면 격자로 만든다. 독립 검수본 전용."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d

from scripts import ear_loft_fit
from scripts.ear_helix_flow import DIGEST, SOURCE
from scripts.map_ear_pairs import camera, surface, trial, work
from workflow.domains.modeling_studio import (
    appearance,
    display_glb,
    ear_seam,
    geometry,
    topology,
)

MODEL = "model.glb"
STEPS = 64


def root_loop(p, f):
    edges, counts, wrong = surface.edge_table(f)
    if wrong or (counts > 2).any():
        raise ValueError("비정상 연결입니다.")
    boundary = edges[counts == 1]
    order = list(boundary[0])
    while len(order) <= len(boundary):
        prev, i = order[-2:]
        hits = boundary[(boundary == i).any(1)].ravel()
        (j,) = hits[(hits != prev) & (hits != i)]
        if j == order[0]:
            break
        order.append(j)
    if len(order) != len(boundary):
        raise ValueError("단일 절개선이 필요합니다.")
    loop = p[order]
    loop = np.roll(loop, -np.argmax(loop[:, 1]), axis=0)
    if loop[10, 2] > loop[-10, 2]:
        loop = loop[np.r_[0, len(loop) - 1 : 0 : -1]]
    return loop


def reference(grid, views):
    front = grid["frontXY"]
    rear = grid["rearXY"][:, 0]

    def world(line, slot):
        origin, axes = camera(slot, views)
        return (np.column_stack((line, np.zeros(len(line)))) - origin) @ np.linalg.inv(
            axes
        ).T

    xyz = (world(front, 0) + world(rear, 4)) / 2
    keep = grid["common"][:, 2:15].all(1)
    if keep.sum() < 40:
        raise ValueError("앞뒤 깊이 공통 구간이 부족합니다.")
    depths = np.stack([grid[k][keep, 2:15] for k in ("frontDepthMm", "rearDepthMm")])
    relief = gaussian_filter1d(
        np.clip(depths[:, :, 7] - depths[:, :, 0], -4, 4), 2, axis=1
    )

    def sample(y):
        width = np.interp(y, xyz[::-1, 1], gaussian_filter1d(-xyz[::-1, 0], 1.4))
        return width, *(np.interp(y, xyz[keep, 1][::-1], v[::-1]) for v in relief)

    return sample


def rings(root, sample, tilt, lobe_gain):
    step = np.linalg.norm(np.roll(root, -1, axis=0) - root, axis=1)
    angle = 2 * np.pi * np.r_[0, np.cumsum(step[:-1])] / step.sum()
    c, s = np.cos(angle), np.sin(angle)
    y = 814 + 31.5 * c + 4 * s
    z = -19 - 6 * c - 25 * s - 2.6 * np.maximum(s, 0)
    width, front, back = sample(y)
    peak = gaussian_filter1d(np.maximum(width, root[:, 0] + 6), 9, mode="wrap")
    rear = (1 + s) / 2
    x = peak + 1.4 - 26 * (1 - rear) ** 2.6
    x = gaussian_filter1d(np.maximum(x, root[:, 0] + 3.5), 10, mode="wrap")

    def level(offset, r, depth=0):
        return np.column_stack(
            (x + offset, 814 + (y - 814) * r, -19 + (z + 19) * r + depth)
        )

    def bridge(t, r):
        end = level(0, r)
        end[:, 0] = root[:, 0] + t * (x - root[:, 0])
        return end

    controls = [
        root,
        root
        + np.column_stack(
            (
                np.full(len(root), 1.2),
                0.05 * (814 - root[:, 1]),
                0.05 * (-19 - root[:, 2]),
            )
        ),
        bridge(0.24, 0.83),
        bridge(0.48, 0.82),
        bridge(0.54, 0.96),
        bridge(0.62, 1.02),
        level(-0.14 * (x - root[:, 0]), 0.98, -0.15 * back),
        level(0, 0.90, 0.2 * front),
        level(-0.5, 0.78),
        level(-3, 0.67),
        level(-6, 0.61),
        level(-3, 0.48),
        level(-6, 0.36),
        level(-9, 0.22),
    ]
    center = np.array([74, 814, -19])
    controls.append(np.broadcast_to(center, root.shape))
    t = np.linspace(0, len(controls) - 1, STEPS, endpoint=False)
    rings = PchipInterpolator(np.arange(len(controls)), controls, axis=0)(t)
    # 이륜 안쪽은 귓불로 갈수록 완만해지고, 이개강 앞에서 이주가 돌출된다.
    r = np.clip((14 - t[:, None]) / 7, 0, 1)
    u = (rings[:, :, 2] + 18) / 25
    v = (rings[:, :, 1] - 814) / 30
    floor = 79 - 8 * u + 1.2 * v

    def bump(a, b, w, h):
        return np.exp(-(((u - a) / w) ** 2) - ((v - b) / h) ** 2)

    ridge = -0.37 + 1.6 * (v - 0.02) ** 2
    anti = 5.0 * np.exp(-(((u - ridge) / 0.15) ** 2) - ((v - 0.03) / 0.53) ** 4)
    fork = 3.0 * np.exp(
        -(((v - 0.32 + 0.48 * u) / 0.10) ** 2) - ((u + 0.02) / 0.36) ** 4
    )
    bowl = -6 * bump(0.14, -0.04, 0.34, 0.33)
    tragus = 4 * bump(0.56, -0.12, 0.17, 0.19)
    lobe = 4 * bump(0.02, -0.67, 0.5, 0.28)
    inner = floor + anti + fork + bowl + tragus + lobe
    inner = np.minimum(inner, peak + 0.5)
    blend = np.clip((0.95 - r) / 0.34, 0, 1)
    blend = blend**2 * (3 - 2 * blend)
    rings[:, :, 0] += blend * (inner - rings[:, :, 0])
    # 외측 돌출점을 전방으로 기울이고 후연은 측면 기준에 남긴다.
    outward = np.logaddexp(0, (rings[:, :, 0] - 79) / 1.5) * 1.5
    weight = np.clip((-rings[:, :, 2] - 12) / 22, 0, 1)
    rings[:, :, 2] += outward * weight * tilt * np.clip((t[:, None] - 2) / 3, 0, 1)
    # 절개선과 경계 바로 옆은 그대로 두고 표면의 단면 사이 기울기를 정리한다.
    rings[5:-2] = gaussian_filter1d(rings, 1, axis=0)[5:-2]
    lobe_mask = np.clip((-v - 0.33) / 0.45, 0, 1) * np.clip((t[:, None] - 1) / 3, 0, 1)
    lobe_mask *= lobe_gain
    rings[:, :, 0] += (
        lobe_mask * (np.minimum(peak + 1, 79 - 4 * u) - rings[:, :, 0]) * 0.52
    )
    rings[:, :, 2] += lobe_mask * 1.5
    rings[:, :, 1] -= lobe_mask * 1.3
    center[0] = float(np.mean(rings[-1, :, 0]))
    return rings, center


def loft(p, f, sample, tilt=0.48, lobe_gain=0.35):
    if not 0 <= tilt <= 1 or not 0 <= lobe_gain <= 1:
        raise ValueError("기울기와 귓불 보정량은 0~1입니다.")
    root = root_loop(p, f) * 1000
    levels, center = rings(root, sample, tilt, lobe_gain)
    ids = np.arange(levels.shape[0] * len(root)).reshape(levels.shape[:2])
    a, b = ids[:-1].ravel(), np.roll(ids[:-1], -1, axis=1).ravel()
    c, d = a + len(root), b + len(root)
    faces = np.vstack(
        [
            np.column_stack((a, c, b)),
            np.column_stack((c, d, b)),
            np.column_stack(
                (ids[-1], np.full(len(root), ids.size), np.roll(ids[-1], -1))
            ),
        ]
    )
    return np.vstack([levels.reshape(-1, 3), center]) * 0.001, faces


def run(root, grid, out, tilt, lobe_gain, pairs=None, strength=1.0):
    blob = work.read_asset(root, work.entries(root)[SOURCE], work.MODEL)
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("기준본이 다릅니다.")
    model = geometry.parse_binary_model(blob)
    count = len(list(model.collect_mesh_parts()))
    part = surface.read_part(model, count - 2)
    views = json.loads((root / trial.INPUTS / trial.VIEWS).read_text())
    with np.load(grid) as data:
        p, f = loft(*part[2:4], reference(data, views), tilt, lobe_gain)

    coefficients=[]
    if pairs is not None:
        report=json.loads(pairs.read_text())
        if report["sourceHash"]!=DIGEST or report["views"]!=views:raise ValueError("원본 해시 또는 카메라 불일치")
        p,coefficients=ear_loft_fit.fit(p,f,STEPS,report,strength)
    for i, sign in enumerate((1, -1)):
        part = surface.read_part(model, count - 2 + i)
        attrs = part[1][display_glb.ATTRIBUTES]
        key = appearance.VERTEX_COLOR_FIELD
        index = attrs[key]
        colors = model.read_accessor_values(index)
        attrs[key] = model.append_accessor_values(
            np.tile(np.median(colors, axis=0), (len(p), 1)),
            model.document[display_glb.ACCESSORS][index]["type"],
        )
        surface.write_part(
            model,
            part,
            p if sign == 1 else p * surface.REFLECTION,
            f if sign == 1 else f[:, ::-1],
        )
    saved = display_glb.compact_model(model)
    result = validate(saved, views)
    result.update(
        tilt=tilt,
        coefficients=coefficients,strength=strength,
        lobeGain=lobe_gain,
        sourceHash=DIGEST,
        gridHash=hashlib.sha256(grid.read_bytes()).hexdigest(),
        merged=False,
        registered=False,
    )
    print(result, flush=True)
    out.mkdir(exist_ok=False)
    (out / trial.REPORT).write_text(json.dumps(result, indent=2, allow_nan=False))
    (out / MODEL).write_bytes(saved)


def validate(blob, views):
    """양쪽 저장 좌표로 절개선 일치와 교차를 재검사한다."""
    saved = geometry.parse_binary_model(blob, readonly=True)
    count = len(list(saved.collect_mesh_parts()))
    head, left, right = [
        surface.read_part(saved, i)[2:4] for i in (0, count - 2, count - 1)
    ]
    seam = ear_seam.inspect([head, left, right])
    if not ear_seam.aligned(seam):
        raise ValueError(f"절개선 대응 오류 {seam}")
    symmetry = float(np.max(abs(left[0] * surface.REFLECTION - right[0])) * 1000)
    errors = [
        (topology.self_intersections(q, g)["count"], ear_seam.seam_hits(head, q, g))
        for q, g in (left, right)
    ]
    if symmetry > 0.0001 or any(a or b for a, b in errors):
        raise ValueError(f"대칭 또는 교차 오류 {symmetry} {errors}")
    return {
        "seam": seam,
        "symmetryMm": symmetry,
        "intersectionCounts": errors,
        "thickness": thickness(left, views),
    }


def thickness(mesh, views):
    """정면에서 2, 5, 10픽셀 안쪽까지의 광선에서 귀의 앞뒤 표면 차이를 측정한다."""
    p, f = mesh
    result = []
    origin, axes = camera(0, views)
    projected = (p * surface.REFLECTION * 1000) @ axes.T + origin
    for y in range(175, 251):
        tri = projected[f]
        flags = tri[:, :, 1] > y
        tri = tri[flags.any(1) & ~flags.all(1)]
        other = np.roll(tri, -1, axis=1)
        cross = (tri[:, :, 1] > y) != (other[:, :, 1] > y)
        u, v = tri[cross], other[cross]
        points = u + (v - u) * ((y - u[:, 1]) / (v[:, 1] - u[:, 1]))[:, None]
        segments = points.reshape(-1, 2, 3)
        row = []
        for offset in (2, 5, 10):
            x = points[:, 0].min() + offset
            a, b = segments[:, 0], segments[:, 1]
            cut = (a[:, 0] > x) != (b[:, 0] > x)
            a, b = a[cut], b[cut]
            hits = a[:, 2] + (x - a[:, 0]) * (b[:, 2] - a[:, 2]) / (b[:, 0] - a[:, 0])
            row.append(float(np.ptp(hits)) if len(hits) == 2 else np.nan)
        result.append(row)
    return {
        "insetsPx": [2, 5, 10],
        "rows": len(result),
        "valid": np.isfinite(result).sum(axis=0).tolist(),
        "medianMm": np.nanmedian(result, axis=0).tolist(),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("grid", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--tilt", type=float, default=0.48)
    parser.add_argument("--lobe-gain", type=float, default=0.35)
    parser.add_argument("--pairs",type=Path)
    parser.add_argument("--strength",type=float,default=1.)
    args = parser.parse_args()
    run(args.root, args.grid, args.out, args.tilt, args.lobe_gain,args.pairs,args.strength)
