"""r27.61의 외부 윤곽을 보존하며 안와 내벽과 독립 안구 채색을 조정한다."""

import hashlib
import json
from functools import partial
import numpy as np
from . import (
    appearance,
    depth_contours,
    display_glb,
    geometry,
    head_sheet,
    ocular_rig,
    replay_brow,
    replay_gaze,
    replay_lashes as lash,
    surface,
    trial_review,
    work_review,
)

SOURCE = "replay-orbitLight-r27.61"
DIGEST = "adf371bb620905ad2f127ac6a6942ebfe54c17bff3e11731f3e8a1efdedb41cb"
WALL_COUNT = (lash.LID_START - lash.SOCKET_START) // 2
WALL_RADIUS_MM = 21.65
EYE_DEPTH_MM = 46
SLOTS = (0, 1, 7, 2, 6)
METRICS = "socketViews"
# 정면, 양 사선과 측면의 가시 안구 화소로 정합한 sRGB 변위다.
IRIS_TONES = (
    12.541361022062446,
    27.52961230046089,
    16.575970997574345,
    -6.526332217972047,
    -11.249112480689279,
    20.0,
    0.0,
    17.561034284910875,
)


def fit_wall(points, strength):
    """눈꼬리와 외부 입구를 고정하고 안구에서 충분히 떨어진 내벽만 이동한다."""
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("안와 강도는 0에서 1 사이로 지정하세요.")
    result = points.copy()
    for side, sign in enumerate((-1, 1)):
        start = lash.SOCKET_START + WALL_COUNT * side
        section = slice(start, start + WALL_COUNT)
        q = points[section] * 1000
        delta = q - np.array([sign * 34.65, 829.68, EYE_DEPTH_MM])
        radii = np.linalg.norm(delta, axis=1)
        if np.any(radii <= 0):
            raise ValueError("안구 중심과 겹치는 내벽 정점이 있습니다.")
        weight = strength * np.clip((radii - WALL_RADIUS_MM) / 1.2, 0, 1)
        weight *= np.clip((44 - abs(q[:, 0])) / 11, 0, 1)
        weight *= np.clip((62 - q[:, 2]) / 6, 0, 1)
        result[section] = 0.001 * (
            q + weight[:, None] * delta * (WALL_RADIUS_MM / radii - 1)[:, None]
        )
    return result


def color(offset, sign, params):
    x, y, z = offset.T / replay_gaze.IRIS_RADIUS
    x = x * sign
    radius = np.hypot(x, y)
    ring, shine, glow, halo, warmth, edge, white, shade = params
    base = (
        ocular_rig.eye_colors(offset, sign, replay_gaze.IRIS_RADIUS) ** (1 / 2.2) * 255
    )
    region = (z > 0) & (radius < 1.06)
    delta = np.zeros_like(base)
    angle = np.arctan2(y, x)
    lower = np.clip(-y / 0.6, 0, 1)
    delta += (
        ring
        * lower
        * np.exp(-(((radius - 0.68) / 0.115) ** 2))
        * (1 + 0.23 * np.cos(19 * angle) + 0.18 * np.cos(33 * angle))
    )[:, None] * [1, 0.95, 0.65]
    delta += (shine * np.exp(-((x - 0.18) ** 2 + (y - 0.32) ** 2) / 0.016))[:, None] * [
        1,
        0.9,
        0.8,
    ]
    delta += (glow * np.exp(-((x - 0.31) ** 2 + (y - 0.43) ** 2) / 0.10))[:, None] * [
        1,
        0.88,
        0.8,
    ]
    delta += (halo * np.exp(-(((radius - 0.48) / 0.14) ** 2)))[:, None] * [1, 0.6, 0.3]
    delta += (warmth * np.exp(-(((radius - 0.68) / 0.24) ** 2)))[:, None] * [
        1,
        0.6,
        0.3,
    ]
    delta += (edge * np.exp(-(((radius - 0.92) / 0.07) ** 2)))[:, None] * [
        1,
        0.62,
        0.28,
    ]
    iris = base + delta * region[:, None]
    sclera = np.clip((radius - 0.96) / 0.12, 0, 1) * (z > 0)
    iris += sclera[:, None] * (
        white * np.array([0.28, 0.7, 1]) - shade * np.clip(y + 0.25, 0, 1)[:, None]
    )
    return np.clip(iris, 0, 255)


def paint_eyes(source):
    model = geometry.parse_binary_model(source)
    joints = model.document[display_glb.SKINS][0][replay_gaze.JOINTS]
    for index, sign in ((1, 1), (2, -1)):
        _, primitive, points, _, _ = surface.read_part(model, index)
        center = np.array(model.nodes[joints[index - 1]][geometry.NODE_POSITION_FIELD])
        pigment = color(points - center, sign, IRIS_TONES)
        primitive[display_glb.ATTRIBUTES][appearance.VERTEX_COLOR_FIELD] = (
            model.append_accessor_values(
                (pigment / 255) ** 2.2, geometry.GLB_VECTOR_FORMAT
            )
        )
    return display_glb.compact(model.serialize_binary_model())


def visible_wall(indices, weights):
    """경계 삼각형에서 첫 정점의 부품 번호에 의존하지 않는다."""
    inside = (indices >= lash.SOCKET_START) & (indices < lash.LID_START)
    return (inside * weights).sum(axis=1) > 0.5


def measure(blob, views, reference):
    model = geometry.parse_binary_model(blob, readonly=True)
    start = len(surface.read_part(model, 0)[2])
    end = start + sum(len(surface.read_part(model, i)[2]) for i in (1, 2))
    vertices, faces, colors = trial_review.assembled(blob)
    result = []
    for slot in SLOTS:
        _, mask, ids, weights = depth_contours.rasterize(
            vertices, faces, slot, views[slot]
        )
        wall = visible_wall(ids, weights)
        depth = (vertices[ids[wall], 2] * weights[wall]).sum(axis=1) * 1000
        y, x = np.where(mask)
        y -= (len(mask) - head_sheet.SIZE) // 2
        eye = (
            ((ids >= start) & (ids < end)).all(axis=1)
            & (y >= 0)
            & (y < head_sheet.SIZE)
        )
        if not eye.any():
            raise ValueError("비교할 안구 화소가 없습니다.")
        actual = (colors[ids[eye]] * weights[eye, :, None]).sum(1)
        error = np.abs(actual - reference[slot, y[eye], x[eye]]).mean()
        result.append(
            dict(
                slot=slot,
                wallPixels=int(wall.sum()),
                behindPivot=int((depth < EYE_DEPTH_MM).sum()),
                eyePixels=int(eye.sum()),
                eyeRgbMae=float(error),
            )
        )
    return result


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.61 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("r27.61 원본 해시를 확인하세요.")
    result = replay_brow.build(paint_eyes(source), partial(fit_wall, strength=0.9))
    inputs = root / trial_review.INPUTS
    views = json.loads((inputs / trial_review.VIEWS).read_text())
    with np.load(inputs / trial_review.DEPTH / head_sheet.ARCHIVE) as sheet:
        reference = sheet[trial_review.RGB]
    report = dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=lash.verify_blink(result),
    )
    report[METRICS] = dict(
        before=measure(source, views, reference),
        after=measure(result, views, reference),
    )
    return result, report
