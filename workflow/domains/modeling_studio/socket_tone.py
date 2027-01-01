"""r27.95 안와에서 사선으로 노출되는 내측 벽의 과도한 갈색을 완화한다."""

import hashlib
import numpy as np
from . import (
    appearance,
    display_glb,
    fresh_balanced,
    geometry,
    replay_lashes,
    surface,
    work_review,
)
from .replay_aperture import smooth

SOURCE = "replay-jawBalance-r27.95"
STAGE = "socketTone"
STRENGTH = "socketToneStrength"
WALL = slice(replay_lashes.SOCKET_START, replay_lashes.LID_START)
TONE = np.array([211.0, 139.0, 93.0])


def tint(points, linear, strength):
    """비측 깊은 내벽만 보간한다. 앞쪽 눈구석과 외측 벽의 원색을 보존한다."""
    if type(strength) not in (float, int) or not 0 <= strength <= 1:
        raise ValueError("안와 색상 강도는 0~1 범위입니다.")
    x, y, z = points.T * 1000
    weight = (
        strength
        * smooth((18 - abs(x)) / 5)
        * smooth((63 - z) / 7)
        * smooth((z - 39) / 9)
        * smooth((17 - abs(y - 826)) / 7)
    )
    result = linear.copy()
    active = weight > 0
    rgb = 255 * np.clip(linear[active], 0, 1) ** (1 / 2.2)
    rgb += weight[active, None] * (TONE - rgb)
    result[active] = (rgb / 255) ** 2.2
    return result


def apply_generated(blob, strength):
    if hashlib.sha256(blob).hexdigest() != fresh_balanced.RESULT_HASH:
        raise ValueError("안와 색상 기준본을 확인하세요.")
    model = geometry.parse_binary_model(blob)
    _, primitive, points, _, _ = surface.read_part(model, 0)
    attrs = primitive[display_glb.ATTRIBUTES]
    field = appearance.VERTEX_COLOR_FIELD
    colors = model.read_accessor_values(attrs[field]).copy()
    adjusted = tint(points[WALL], colors[WALL], strength)
    count = int(np.any(adjusted != colors[WALL], axis=1).sum())
    report = dict(
        stages=[dict(reviewId=SOURCE, sha256=fresh_balanced.RESULT_HASH)],
        tintedVertices=count,
    )
    report[STRENGTH] = strength
    if not count:
        return blob, report
    colors[WALL] = adjusted
    attrs[field] = model.append_accessor_values(colors, geometry.GLB_VECTOR_FORMAT)
    return display_glb.compact(model.serialize_binary_model()), report


def from_reviews(root, strength=1.0):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.95 검수본이 필요합니다.")
    return apply_generated(
        work_review.read_asset(root, item, work_review.MODEL), strength
    )
