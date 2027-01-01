"""기존 두상 검수본은 보존하고 절개선에 원래 내부 구조를 연결한 시험본을 만든다."""

import hashlib

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d

from scripts.ear_cross_section import section_lines
from scripts.ear_section_probe import SAMPLES
from workflow.domains.modeling_studio import (
    display_glb,
    geometry,
    surface,
)
from workflow.domains.modeling_studio import ear_cut as cut

CUT_HASH = "caa040a552b6ec321b0ea1fbc9fa4e53d9f48406a1c8753d6887dd0d1b5b4ce0"


def join(source, opened):
    if (
        hashlib.sha256(source).hexdigest() != cut.SOURCE_HASH
        or hashlib.sha256(opened).hexdigest() != CUT_HASH
    ):
        raise ValueError("r27.134와 r27.136 검수본이 필요합니다.")
    model = geometry.parse_binary_model(source)
    part = surface.read_part(model, 0)
    p, f = part[2:4]
    q, g = surface.read_part(geometry.parse_binary_model(opened, readonly=True), 0)[2:4]
    limit = cut.DEFAULT_MM / 1000
    _, inside, keep, anchors, factors = cut.clip(p, f, limit)
    _, outside, sel, pairs, _ = cut.clip(p, f, limit, exterior=True)
    if not np.array_equal(inside, g) or not np.array_equal(q[: keep.sum()], p[keep]):
        raise ValueError("절개선 정점 순서가 달라졌습니다.")
    lookup = {tuple(pair): i + len(p) for i, pair in enumerate(anchors)}
    donor = np.r_[np.flatnonzero(sel), [lookup[tuple(pair[::-1])] for pair in pairs]]
    retained = np.r_[np.flatnonzero(keep), np.arange(len(anchors)) + len(p)]
    vertices = np.vstack([p, q[keep.sum() :]])
    faces = np.vstack([retained[g], donor[outside]])
    _, counts, wrong = surface.edge_table(faces)
    if wrong or np.any(counts != 2):
        raise ValueError("절개선 접합에 실패했습니다.")
    return model, part, vertices, faces, anchors, factors, sel


def fit(data, grid, strength, *, sections=()):
    """측면 후연을 단면에 맞춘다. 절개선을 고정하고 후연에서 멀어질수록 변위를 줄인다."""
    _, _, points, faces, _, _, sel = data
    mm = points * 1000
    tri = mm[faces]
    tri = tri[(tri[:, :, 0] > 70).any(1)]
    guide = grid[:, SAMPLES]
    upper = [
        row["sideLimitMm"]
        for row in sections
        if row.get("sideLimitMm") and row["sideLimitMm"][1] > guide[-1, 1] + 1
    ]
    if upper:
        guide = np.vstack([guide, sorted(upper, key=lambda point: point[1])])
    heights = np.arange(np.ceil(guide[0, 1]), np.floor(guide[-1, 1]) + 1)
    centers = []
    for y in heights:
        lines = section_lines(
            tri[(tri[:, :, 1].min(1) < y) & (tri[:, :, 1].max(1) >= y)], y
        ).reshape(-1, 2)
        outer = lines[lines[:, 0] > 72]
        centers.append(outer[outer[:, 1].argmax()])
    center = gaussian_filter1d(centers, 1.3, axis=0)
    target = PchipInterpolator(guide[:, 1], guide[:, [0, 2]])(heights) * [1, -1]
    ids = np.flatnonzero(sel)
    x, y, z = mm[ids].T
    cx, back, dx, db = [
        np.interp(y, heights, col)
        for col in np.column_stack([center, target - center]).T
    ]
    fade = np.clip((np.minimum(y - heights[0], heights[-1] - y) + 6) / 7, 0, 1)
    weight = (
        strength
        * fade**2
        * (3 - 2 * fade)
        * np.exp(-(((abs(x) - cx) / 6) ** 2) - ((z + back) / 5) ** 2)
    )
    weight *= np.clip((abs(x) - 74.5) / 4, 0, 1) ** 2
    mm[ids, 2] -= weight * db
    mm[ids, 0] += weight * np.sign(x) * dx * 0.3
    return (mm / 1000).astype(np.float32).astype(float)


def encode(data, points):
    model, part, _, faces, anchors, factors, sel = data
    cut.write_patch(model, part, points, faces, np.arange(len(sel)), anchors, factors)
    return display_glb.compact_model(model)
