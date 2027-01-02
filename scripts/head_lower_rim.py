"""아래 눈꺼풀의 피부 정점색만 조정하고 정면 원화의 하단 경계와 대조한다."""

from hashlib import sha256

import numpy as np

from scripts.head_iris import (
    appearance,
    display_glb,
    geometry,
    material,
    ocular_rig,
    surface,
)
from scripts.head_iris import eye_opening as eye
from scripts.head_lid_seal import BACK, LID_END, LID_START, ROWS, WIDTH

SOURCE_HASH = "709bfd458110c6be864d0d5e03c20a36e5719fbbe924fd7847785b7b41a203c7"
# 정면 두 조명에서 양 눈에 공통으로 추정한 층별 sRGB 보정값
KNOTS = (0, 4, 8, 11, 13, 15, 16, 20, 25, 30)
OFFSETS = np.array(
    [
        [0, 0, 0],
        [0, 39, 50],
        [0, 20, 27],
        [-8, -2, 7],
        [-27, -17, -8],
        [-40, -30, -17],
        [-8, -7, -5],
        [-3, -2, -2],
        [-1, -1, -1],
        [0, 0, 0],
    ]
)


def tint(points, colors, strength, fade_mm=6):
    """앞면 가장자리로 갈수록 혈색을 더한다. 눈꼬리까지 부드럽게 감쇠한다."""
    if not 0 <= strength <= 1:
        raise ValueError("눈꺼풀 농도는 0~1 사이여야 합니다.")
    edges = points[LID_START:LID_END].reshape(2, ROWS, WIDTH, 3)
    y = edges[:, BACK - 1, :, 1] * 1000
    lower = np.clip((831 - y) / fade_mm, 0, 1)
    profile = np.column_stack(
        [np.interp(np.arange(ROWS), KNOTS, channel) for channel in OFFSETS.T]
    )
    shift = (strength * lower[:, None, :, None] * profile[None, :, None, :]).reshape(
        -1, 3
    )
    result = colors.copy()
    region = result[LID_START:LID_END]
    active = np.any(shift != 0, axis=1)
    region[active] = (
        np.clip(region[active] ** (1 / 2.2) + shift[active] / 255, 0, 1) ** 2.2
    )
    return result


def build(data, strength, fade_mm=6):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.258 두상을 확인하세요.")
    model = geometry.parse_binary_model(data)
    _, prim, p, _, _ = surface.read_part(model, 0)
    attrs = prim[ocular_rig.ATTRIBUTES]
    rgb = model.read_accessor_values(attrs[appearance.VERTEX_COLOR_FIELD])
    attrs[appearance.VERTEX_COLOR_FIELD] = model.append_accessor_values(
        tint(p, rgb, strength, fade_mm), geometry.GLB_VECTOR_FORMAT
    )
    return display_glb.compact_model(model)


def lower_mask(index):
    """원화 개안선 하단의 안쪽 1px과 바깥쪽 3px을 같은 위치에서 측정한다."""
    mask = eye.reference(index)
    bottom = mask.shape[0] - 1 - np.argmax(mask[::-1], axis=0)
    distance = (np.arange(mask.shape[0])[:, None] - bottom) / eye.ZOOM
    return ((distance >= -1) & (distance <= 3) & mask.any(axis=0))[
        :: eye.ZOOM, :: eye.ZOOM
    ]


def errors(data, views, refs):
    mesh = material.assemble(geometry.parse_binary_model(data, readonly=True))
    frames = [
        material.render(mesh, views, 0, light=light)[1]
        for light in (material.KEY_LIGHT, material.FILL_LIGHT)
    ]
    scores = []
    for i, (_, x) in enumerate(eye.CROPS[:2]):
        left = x - eye.WIDTH // 2
        crop = np.s_[eye.TOP : eye.TOP + eye.HEIGHT, left : left + eye.WIDTH]
        region = lower_mask(i)
        target = refs[0][crop][region].astype(float)
        scores.append([float(np.abs(f[crop][region] - target).mean()) for f in frames])
    return scores


def build_band(data, fade_mm):
    """하단 색이 눈꼬리로 갈수록 약해지는 세로 폭을 mm로 제어한다."""
    if not 3 <= fade_mm <= 9:
        raise ValueError("눈꼬리 감쇠 폭은 3~9mm입니다.")
    return build(data, 1, fade_mm)
