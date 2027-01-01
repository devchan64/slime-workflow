"""상안검 뿌리와 폐안 위치를 보존하며 속눈썹 단면과 색을 조절한다."""

import hashlib
import numpy as np
from scipy.interpolate import PchipInterpolator
from . import (
    geometry,
    surface,
    display_glb,
    appearance,
    replay_lashes as lash,
    work_review,
)

SOURCE = "replay-lidArc-r27.43"
DIGEST = "e449b7fdf371b561c8e1f3ffca8f728014b2a0ec9500722e48af32e0942ca5f5"


def build(source):
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("r27.43 원본을 확인하세요.")
    return apply_generated(source)


def apply_generated(source):
    """검증된 생성 파이프라인 안에서만 같은 정점 배치에 적용한다."""
    model = geometry.parse_binary_model(source)

    def vec(v):
        return model.append_accessor_values(
            v, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    for i in (8, 9):
        _, pr, p, f, _ = surface.read_part(model, i)
        target = pr[display_glb.TARGETS][0]
        closed = p + model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        a = p.copy().reshape(-1, 12, 3)
        u = np.linspace(0, 1, len(a))
        s = np.r_[np.linspace(0, 1, 6), np.linspace(1, 0, 6)]
        # 안쪽부터 바깥쪽까지 각 단면의 윗변을 원화의 곡선에 맞춘다.
        correction = PchipInterpolator(
            np.arange(0, 56, 5),
            [0, 1.6, 2.8, 2.8, 1.2, 0.65, 0.1, -0.3, -0.15, -0.2, -0.48, -2.65],
        )(np.arange(56))
        a[:, :, 1] += correction[:, None] * s * 0.00065
        a[:, :, 0] -= (1 if i == 8 else -1) * 0.00035 * (u[:, None] ** 7) * s
        a[:, :, 1] -= (
            0.0005
            * np.exp(-(((u[:, None] - 0.88) / 0.15) ** 2))
            * np.sin(np.pi * s) ** 2
        )
        a[:, :, 2] += 0.00065 * (u[:, None] ** 2) * s
        a = a.reshape(-1, 3)
        n = surface.calculate_vertex_normals(a, f)
        pr[display_glb.ATTRIBUTES].update(POSITION=vec(a), NORMAL=vec(n))
        target.update(
            POSITION=vec(closed - a),
            NORMAL=vec(surface.calculate_vertex_normals(closed, f) - n),
        )
        warmth = (
            np.sin(s * np.pi)[None, :, None] * np.sin(np.pi * u[:, None, None]) ** 0.45
        )
        color = (
            np.array([42, 17, 8])
            + warmth * [29, 17, 9]
            + (1 - u[:, None, None]) ** 6 * [24, 13, 7]
        )
        pr[display_glb.ATTRIBUTES][appearance.VERTEX_COLOR_FIELD] = vec(
            (color.reshape(-1, 3) / 255) ** 2.2
        )
    return display_glb.compact(model.serialize_binary_model())


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("같은 프로젝트의 r27.43 눈꺼풀 곡선 검수본이 필요합니다.")
    blob = build(work_review.read_asset(root, item, work_review.MODEL))
    return blob, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=lash.verify_blink(blob),
    )
