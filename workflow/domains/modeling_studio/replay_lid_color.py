"""눈꺼풀 표면과 안쪽 접촉면의 정점 색상만 갱신한다."""

import hashlib
import numpy as np
from scipy.ndimage import gaussian_filter1d
from . import (
    appearance,
    display_glb,
    geometry,
    replay_lashes as lash,
    surface,
    work_review,
)

SOURCE = "replay-lidFold-r27.46"
DIGEST = "00ed374674a8d56d4d8b3e9b26e31d39818c4b2fb2fd4f82034e62f2377725ee"


def clean(colors):
    """피부와 닿는 첫 행을 보존하고, 기존 중간 음영을 접촉선 방향의 연속 그라데이션으로 대체한다."""
    result = colors.copy()
    for side in range(2):
        count = lash.RING_SIZE * lash.LID_ROWS
        start = lash.LID_START + side * count
        grid = result[start : start + count].reshape(lash.LID_ROWS, lash.RING_SIZE, 3)
        skin = 255 * grid[0] ** (1 / 2.2)
        base = gaussian_filter1d(skin, 2, axis=0, mode="wrap")
        u = np.linspace(0, 1, lash.CONTACT_ROW + 1)[:, None, None]
        tone = (1 - u) * skin + u * base
        tone += np.sin(u * np.pi) * [5, 5, 3] - u**5 * [48, 61, 46]
        grid[1 : lash.CONTACT_ROW + 1] = (np.clip(tone[1:], 0, 255) / 255) ** 2.2
        inner = tone[-1] + np.linspace(0, 1, lash.CONTACT_ROW + 1)[1:, None, None] * [
            12,
            7,
            3,
        ]
        grid[lash.CONTACT_ROW + 1 :] = (np.clip(inner, 0, 255) / 255) ** 2.2
    return result


def build(source):
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("r27.46 눈꺼풀 검수본의 해시를 확인하세요.")
    return apply_generated(source)


def apply_generated(source):
    """검증된 생성 파이프라인 안에서만 같은 정점 배치에 적용한다."""
    model = geometry.parse_binary_model(source)
    attrs = surface.read_part(model, 0)[1][display_glb.ATTRIBUTES]
    field = appearance.VERTEX_COLOR_FIELD
    colors = model.read_accessor_values(attrs[field])
    attrs[field] = model.append_accessor_values(
        clean(colors), geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
    )
    return display_glb.compact(model.serialize_binary_model())


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.46 눈꺼풀 검수본이 필요합니다.")
    return build(work_review.read_asset(root, item, work_review.MODEL)), dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)]
    )
