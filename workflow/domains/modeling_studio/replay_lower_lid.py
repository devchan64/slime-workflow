"""r27.68의 눈꺼풀 접촉부와 아래 피부의 정점색을 분리해 조절한다."""

import hashlib
import numpy as np
from . import (
    appearance,
    display_glb,
    geometry,
    replay_lashes as lash,
    surface,
    work_review,
)

SOURCE = "replay-browFit-r27.68"
DIGEST = "b212a8095abe90b9afaea7cbb10ee9b55e9d4c09da368fd9af345f6620e42711"
# 원화 다섯 시점의 피부 표본에서 구한 sRGB 밝기 보정량이다.
WEIGHTS = (
    (-4.05, -13.14, -12.27, 5.18),
    (21.77, 6.26, 3.83, 26.40),
    (12.03, 7.90, 2.20, 3.62),
)


def adjust(colors):
    result = colors.copy()
    count = lash.LID_ROWS * lash.RING_SIZE
    lids = result[lash.LID_START : lash.LID_START + 2 * count].reshape(
        2, lash.LID_ROWS, lash.RING_SIZE, 3
    )
    row = np.arange(lash.LID_ROWS)[:, None]
    col = np.arange(lash.RING_SIZE)[None, :]
    fade = np.clip((col - 28) / 10, 0, 1) * np.clip((95 - col) / 12, 0, 1)
    offset = np.zeros((lash.LID_ROWS, lash.RING_SIZE))
    for height, weights in zip((4, 14, 23), WEIGHTS, strict=True):
        for center, value in zip((36, 50, 65, 80), weights, strict=True):
            offset += value * np.exp(
                -(((row - height) / 5) ** 2) - ((col - center) / 14) ** 2
            )
    # 양쪽 접합 행과 위쪽 속눈썹은 원래 색 배열을 그대로 둔다.
    fade = fade * (row > 0) * (row < lash.LID_ROWS - 1)
    selected = fade > 0
    rgb = 255 * lids[:, selected] ** (1 / 2.2)
    rgb += (offset * fade)[selected, None] * [0.5, 1, 0.85]
    lids[:, selected] = (np.clip(rgb, 0, 255) / 255) ** 2.2
    return result


def build(blob):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("r27.68 미간 정합 검수본을 확인하세요.")
    return apply_generated(blob)


def apply_generated(blob):
    """상위 제작 경로가 입력을 검증한 동일 안면 구조에 적용한다."""
    model = geometry.parse_binary_model(blob)
    attrs = surface.read_part(model, 0)[1][display_glb.ATTRIBUTES]
    field = appearance.VERTEX_COLOR_FIELD
    colors = model.read_accessor_values(attrs[field])
    attrs[field] = model.append_accessor_values(
        adjust(colors), geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
    )
    return display_glb.compact_model(model)


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.68 미간 정합 검수본이 필요합니다.")
    candidate = build(work_review.read_asset(root, item, work_review.MODEL))
    return candidate, dict(stages=[dict(reviewId=SOURCE, sha256=DIGEST)])
