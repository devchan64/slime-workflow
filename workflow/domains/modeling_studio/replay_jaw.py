"""목이 이어진 r27.54에서 하악각과 턱끝을 대칭 조형하고 고정 카메라로 비교한다."""

import hashlib
import json

import numpy as np
from scipy.ndimage import gaussian_filter, minimum_filter1d

from . import (
    depth_contours,
    display_glb,
    geometry,
    head_sheet,
    replay_lashes as lash,
    surface,
    trial_review,
    work_review,
)
from .replay_aperture import smooth

SOURCE = "replay-nares-r27.54"
DIGEST = "4ae858a701adf201a66e538bf5accc41f8c40c7d829a8c72eed08d36fe5df67a"
# r27.1 원화에서 턱선 탐색의 중심이 되는 픽셀 좌표다.
SLOTS = (0, 1, 7, 2, 6)
GUIDES = [
    [
        (144, 313),
        (166, 329),
        (195, 345),
        (208, 347),
        (225, 345),
        (252, 329),
        (272, 314),
    ],
    [
        (140, 271),
        (160, 297),
        (195, 319),
        (240, 337),
        (260, 344),
        (278, 343),
        (289, 337),
    ],
    [
        (109, 337),
        (126, 347),
        (150, 346),
        (191, 332),
        (233, 313),
        (252, 295),
        (269, 269),
    ],
    [
        (202, 286),
        (213, 301),
        (247, 320),
        (257, 335),
        (286, 342),
        (309, 342),
        (319, 338),
    ],
    [(88, 340), (99, 346), (123, 344), (148, 337), (159, 325), (191, 307), (211, 286)],
]


def shape(points, strength):
    """바깥 피부에서 하악각과 턱끝의 높이만 바꾼다."""
    if not 0 <= strength <= 1:
        raise ValueError("턱 보정 강도는 0~1 범위여야 합니다.")
    x, y, z = points.T * 1000
    use = (abs(x) < 59) & (y > 715) & (y < 790) & (z > -10)
    x, y, z = abs(x[use]), y[use], z[use]
    window = (
        smooth((59 - x) / 10)
        * smooth((y - 715) / 13)
        * smooth((790 - y) / 20)
        * smooth((z + 10) / 15)
        * smooth((x + 82 - z) / 17)
        * (1 - smooth((y - 742) / 12) * smooth((39 - x) / 12))
        * smooth((765 + 0.38 * x - y) / 18)
    )

    def bump(lateral, depth, width, length):
        return np.exp(-(((x - lateral) / width) ** 2) - ((z - depth) / length) ** 2)

    delta = (
        -2.55 * bump(39, 30, 12, 19)
        - 1.6 * bump(25, 54, 11, 16)
        + 1.6 * bump(13, 46, 11, 17)
        - 0.3 * bump(5, 68, 14, 15)
    )
    result = points.copy()
    result[use, 1] += 0.001 * strength * window * delta
    return result


def continuous_edge(rows, offsets, response, visible, last):
    """열마다 독립적으로 고른 경계의 급격한 점프를 줄인다. 배경과 맞닿은 턱끝은 고정한다."""
    candidates = rows + offsets
    score = response / np.maximum(response.max(axis=0), 1e-9)
    score[:, visible] = 0
    score[offsets[:, 0] == 0, :] += 0.001
    candidates[:, visible] = last[visible]
    previous = np.zeros_like(candidates)
    costs = -score[:, 0]
    for column in range(1, len(rows)):
        jumps = abs(candidates[:, column, None] - candidates[None, :, column - 1])
        transitions = (
            costs[None, :] + 0.08 * jumps + 0.23 * np.maximum(jumps - 2, 0) ** 2
        )
        previous[:, column] = transitions.argmin(axis=1)
        costs = transitions.min(axis=1) - score[:, column]
    index = costs.argmin()
    edge = np.empty_like(rows)
    for column in reversed(range(len(rows))):
        edge[column] = candidates[index, column]
        index = previous[index, column]
    return edge


def trace(image, mask, guide, reference_mask):
    """턱 아래가 배경이면 마스크 끝을, 목과 겹치면 가이드 주변의 세로 변화가 큰 행을 쓴다."""
    x, y = np.array(guide).T
    columns = np.arange(x[0], x[-1] + 1)
    rows = np.rint(np.interp(columns, x, y)).astype(int)
    score = abs(gaussian_filter(image.astype(float), 1.3, order=(1, 0)))
    offsets = np.arange(-10, 11)[:, None]
    response = score[rows + offsets, columns] * np.exp(-((offsets / 10) ** 2))

    def bottom(body):
        return len(body) - 1 - body[::-1, columns].argmax(0)

    last = bottom(mask)
    visible = (abs(bottom(reference_mask) - rows) < 14) & (abs(last - rows) < 18)
    # 목 옆 경계가 턱끝으로 들어오는 전환부에서는 마스크 하단에 고정하지 않는다.
    visible &= minimum_filter1d(visible, size=9, mode="nearest") | (
        abs(last - rows) <= 1
    )
    edge = continuous_edge(rows, offsets, response, visible, last)
    return columns, edge


def _measure_view(slot, guide, masks, rgb, depth, body):
    start = (len(body) - head_sheet.SIZE) // 2
    crop = slice(start, start + head_sheet.SIZE)
    mask = masks[slot]
    cols, target = trace(rgb[slot, :, :, 1], mask, guide, mask)
    _, actual = trace(np.where(body[crop], depth[crop], -120), body[crop], guide, mask)
    error = actual - target
    return dict(
        slot=slot,
        meanAbsPx=float(abs(error).mean()),
        maxAbsPx=int(abs(error).max()),
        startX=int(cols[0]),
        target=target.tolist(),
        actual=actual.tolist(),
    )


def measure_batch(candidates, faces, inputs):
    """동일 위상 후보의 고정 면만 한 번 투영한다. 이동 정점과 닿는 면은 매번 다시 가림을 계산한다."""
    if not candidates:
        raise ValueError("턱선 후보가 필요합니다.")
    base = candidates[0]
    changed = np.zeros(len(base), dtype=bool)
    for points in candidates:
        if points.shape != base.shape or not np.isfinite(points).all():
            raise ValueError("후보의 정점 배열을 확인하세요.")
        changed |= np.any(points != base, axis=1)
    moving = changed[faces].any(axis=1)
    if not moving.any():
        return [measure(base, faces, inputs) for _ in candidates]
    if moving.all():
        return [measure(points, faces, inputs) for points in candidates]
    ids, local = np.unique(faces[moving].ravel(), return_inverse=True)
    local = local.reshape(-1, 3)
    fixed = faces[~moving]
    views = json.loads((inputs / trial_review.VIEWS).read_text())
    with np.load(inputs / trial_review.DEPTH / head_sheet.ARCHIVE) as data:
        masks = data[trial_review.MASK].astype(bool)
        rgb = data[trial_review.RGB]
    results = [[] for _ in candidates]
    for slot, guide in zip(SLOTS, GUIDES, strict=True):
        view = views[slot]
        depth, body, _, _ = depth_contours.rasterize(base, fixed, slot, view)
        background = np.where(body, depth, -np.inf)
        for points, rows in zip(candidates, results, strict=True):
            patch, visible, _, _ = depth_contours.rasterize(
                points[ids], local, slot, view
            )
            merged = np.where(visible, np.maximum(patch, background), background)
            rows.append(_measure_view(slot, guide, masks, rgb, merged, body | visible))
    return results


def measure(points, faces, inputs):
    views = json.loads((inputs / trial_review.VIEWS).read_text())
    results = []
    with np.load(inputs / trial_review.DEPTH / head_sheet.ARCHIVE) as data:
        masks = data[trial_review.MASK].astype(bool)
        rgb = data[trial_review.RGB]
    for slot, guide in zip(SLOTS, GUIDES, strict=True):
        depth, body, _, _ = depth_contours.rasterize(points, faces, slot, views[slot])
        results.append(_measure_view(slot, guide, masks, rgb, depth, body))
    return results


def build(blob, strength):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("r27.54 원본이 필요합니다.")
    model = geometry.parse_binary_model(blob)
    _, pr, p, f, _ = surface.read_part(model, 0)
    a = shape(p, strength)

    def vec(v):
        return model.append_accessor_values(
            v, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    n = surface.calculate_vertex_normals(a, f)
    pr[display_glb.ATTRIBUTES].update(POSITION=vec(a), NORMAL=vec(n))
    for target in pr[display_glb.TARGETS]:
        end = a + model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        target[geometry.VERTEX_NORMAL_FIELD] = vec(
            surface.calculate_vertex_normals(end, f) - n
        )
    return display_glb.compact(model.serialize_binary_model())


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("같은 프로젝트의 r27.54 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    blob = build(source, 1.0)

    def evaluate(data):
        points, faces = surface.read_part(
            geometry.parse_binary_model(data, readonly=True), 0
        )[2:4]
        return measure(points, faces, root / trial_review.INPUTS)

    return blob, dict(
        before=evaluate(source),
        after=evaluate(blob),
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=lash.verify_blink(blob),
    )
