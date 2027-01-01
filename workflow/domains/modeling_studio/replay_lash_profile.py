"""r27.69에서 개안 시 위 속눈썹의 사선 돌출을 줄이고 폐안 위치를 유지한다."""

import hashlib
import numpy as np

from . import display_glb, geometry, replay_lashes, surface, work_review

SOURCE = "replay-lowerLid-r27.69"
DIGEST = "998d0d5aeeadb631e5ef2918f0efe1ce56014135fc624a60a5859294aa008630"
LASH_PARTS = (8, 9)
DEPTH_RATIO = 0.4
INNER_LIFT_MM = 0.45
WING_INSET_MM = 1.0


def profile(points, sign):
    """양쪽 뿌리에서 변위가 0이 되도록 단면의 끝으로 갈수록 더 많이 이동한다."""
    strip = points.copy().reshape(56, 12, 3)
    along = np.linspace(0, 1, len(strip))[:, None]
    reach = np.r_[np.linspace(0, 1, 6), np.linspace(1, 0, 6)]
    base = strip[:, :1, 2]
    strip[:, :, 2] = base + DEPTH_RATIO * (strip[:, :, 2] - base)
    strip[:, :, 1] += (
        0.001 * reach * INNER_LIFT_MM * np.exp(-(((along - 0.15) / 0.16) ** 2))
    )
    strip[:, :, 0] -= sign * 0.001 * reach * WING_INSET_MM * along**4
    strip[:, [0, -1]] = points.reshape(strip.shape)[:, [0, -1]]
    return strip.reshape(points.shape)


def build(source):
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("r27.69 아래 눈꺼풀 검수본을 확인하세요.")
    return apply_generated(source)


def apply_generated(source):
    """상위 제작 경로가 입력을 검증한 동일 안면 구조에 적용한다."""
    model = geometry.parse_binary_model(source)

    def vector(values):
        return model.append_accessor_values(
            values, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    for index, sign in zip(LASH_PARTS, (1, -1), strict=True):
        _, primitive, points, faces, _ = surface.read_part(model, index)
        target = primitive[display_glb.TARGETS][0]
        closed = points + model.read_accessor_values(
            target[geometry.VERTEX_POSITION_FIELD]
        )
        opened = profile(points, sign)
        normal = surface.calculate_vertex_normals(opened, faces)
        primitive[display_glb.ATTRIBUTES].update(
            POSITION=vector(opened), NORMAL=vector(normal)
        )
        target.update(
            POSITION=vector(closed - opened),
            NORMAL=vector(surface.calculate_vertex_normals(closed, faces) - normal),
        )
    return display_glb.compact_model(model)


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.69 검수본이 필요합니다.")
    candidate = build(work_review.read_asset(root, item, work_review.MODEL))
    return candidate, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=replay_lashes.verify_blink(candidate),
    )
