"""정면 시선을 유지하며 두 구형 안구의 홍채 정점색을 보정한다."""

from hashlib import sha256

import numpy as np

from scripts import head_material_review as material
from workflow.domains.modeling_studio import (
    appearance,
    display_glb,
    eye_opening,
    geometry,
    ocular_rig,
    surface,
)

SOURCE_HASH = "3dd8252305c7dbe930e02ace5d18571baa2cc019e4d0012ed05b308d2d57fa97"
EYES = (1, 2)
# 정면·양 사선의 두 조명에서 좌우 공통으로 맞춘 색 변화량. 가로 위치와 시선은 유지한다.
COLOR_FIT = np.array(
    [
        [10, 6, -1],
        [19, 8, -1],
        [1, 0, -2],
        [1, -1, -2],
        [-11, -8, -6],
        [-15, 0, 5],
        [25, 9, 3],
        [32, 31, 8],
        [11, 7, -1],
    ]
)


def colors(offset, original, radius_mm):
    if not 9 <= radius_mm <= 11:
        raise ValueError("홍채 색 보정 반경은 9~11 mm입니다.")
    x, y, z = offset.T * 1000 / radius_mm
    dist = np.hypot(x, y)
    base = original ** (1 / 2.2) * 255
    basis = np.column_stack(
        [
            np.exp(-(((dist - r) / 0.22) ** 2) - ((y - h) / 0.45) ** 2) * (z > 0)
            for r in (0.1, 0.6, 0.9)
            for h in (-0.65, 0, 0.65)
        ]
    )
    shift = basis @ COLOR_FIT
    shift *= np.clip((234 - base[:, 0, None]) / 80, 0, 1)
    return (np.clip(base + shift, 0, 255) / 255) ** 2.2


def build(data, radius_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("홍채 조정은 r27.254 전체 두상에서 시작합니다.")
    model = geometry.parse_binary_model(data)
    for i in EYES:
        _, prim, p, _, _ = surface.read_part(model, i)
        center = (p.max(0) + p.min(0)) / 2
        rgb = colors(
            p - center,
            model.read_accessor_values(
                prim[ocular_rig.ATTRIBUTES][appearance.VERTEX_COLOR_FIELD]
            ),
            radius_mm,
        )
        prim[ocular_rig.ATTRIBUTES][appearance.VERTEX_COLOR_FIELD] = (
            model.append_accessor_values(rgb, geometry.GLB_VECTOR_FORMAT)
        )
    return display_glb.compact_model(model)


def errors(data, views, refs):
    """손으로 표시한 원화 눈 안쪽과 실제 노출된 구면의 공통 픽셀만 비교한다."""
    model = geometry.parse_binary_model(data, readonly=True)
    mesh = material.assemble(model)
    p, f, _, _, labels = mesh
    scores = []
    for slot in material.SLOTS:
        origin, axes = material.blink.ear.review.camera(slot, views)
        ids = appearance.visible_triangle_samples(p @ axes.T + origin, f)[0][
            : material.SIZE
        ]
        visible = (ids >= 0) & np.isin(labels[ids], EYES)
        frames = [
            material.render(mesh, views, slot, light=light)[1]
            for light in (material.KEY_LIGHT, material.FILL_LIGHT)
        ]
        for index, (view, x) in enumerate(eye_opening.CROPS):
            if view != slot:
                continue
            left = x - eye_opening.WIDTH // 2
            crop = np.s_[
                eye_opening.TOP : eye_opening.TOP + eye_opening.HEIGHT,
                left : left + eye_opening.WIDTH,
            ]
            region = (
                eye_opening.reference(index)[:: eye_opening.ZOOM, :: eye_opening.ZOOM]
                & visible[crop]
            )
            if not region.any():
                raise ValueError("원화와 안구의 공통 영역이 없습니다.")
            target = refs[slot][crop][region].astype(float)
            scores.append(
                [float(np.abs(frame[crop][region] - target).mean()) for frame in frames]
            )
    return scores


# r27.1의 96×52 px 눈 확대창에서 반사광을 제외하고 읽은 동공 중심 근사치.
PUPIL_MARKS = ((53, 26), (47, 25), (57, 25), (29, 24), (55, 27), (36, 26))


def projected_poles(data, views):
    """동공색과 눈꺼풀 가림의 영향을 받지 않는 구면의 +Z 극을 원화와 비교한다."""
    model = geometry.parse_binary_model(data, readonly=True)
    poles = []
    for index in EYES:
        points = surface.read_part(model, index)[2] * 1000
        pivot = (points.min(0) + points.max(0)) / 2
        poles.append(pivot + [0, 0, np.linalg.norm(points - pivot, axis=1).mean()])
    rows = []
    for (slot, x), mark in zip(eye_opening.CROPS, PUPIL_MARKS, strict=True):
        origin, axes = material.blink.ear.review.camera(slot, views)
        uv = np.array(poles) @ axes.T + origin
        nearest = np.argmin(abs(uv[:, 0] - x))
        offset = uv[nearest, :2] - [x - eye_opening.WIDTH // 2, eye_opening.TOP] - mark
        rows.append({"slot": slot, "eye": EYES[nearest], "offsetPx": offset.tolist()})
    return rows
