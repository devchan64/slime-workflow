"""r27.84의 안구·안와·눈꺼풀·속눈썹을 회전 본 중심에서 함께 조정한다."""

import hashlib
import numpy as np
from . import (
    display_glb,
    geometry,
    replay_aperture,
    replay_gaze,
    replay_inner_brow,
    replay_lashes,
    surface,
    work_review,
)

SOURCE = "replay-browSplit-r27.84"
DIGEST = "1c7523939d96024def80f2ad3b973740d445c701a4d2128c33d258fea95a5a62"
SHIFT_MM = (-1.0, -0.29, -0.4)
GROWTH = 0.036
PARTS = (0, 1, 2, 8, 9)


def transform(points, centers, strength, *, skin=False, lashes=False):
    """안구는 균일 확대하고 안와 밖은 완만하게 감쇠한다. 속눈썹 부착 간격은 고정한다."""
    strength = replay_inner_brow.validate_strength(strength)
    x = points[:, 0] * 1000
    signs = np.sign(x)
    offset = points - centers[(x < 0).astype(int)]
    shift = np.tile(np.array(SHIFT_MM) * 0.001, (len(x), 1))
    shift[:, 0] *= signs
    if lashes:
        offset[:, 2] -= 0.001 * replay_lashes.ROOT_GAP_MM
    delta = shift + GROWTH * offset
    if skin:
        smooth = replay_aperture.smooth
        distance_mm = np.linalg.norm(offset, axis=1) * 1000
        w = smooth((31.5 - distance_mm) / 5) * smooth(abs(x) / 10)
        delta *= w[:, None]
    return points + strength * delta


def build(blob, strength=1.0):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("r27.84 검수본을 확인하세요.")
    return apply_generated(blob, strength)


def apply_generated(blob, strength=1.0):
    """상위 제작 경로가 입력을 검증한 동일 안면 구조에 적용한다."""
    model = geometry.parse_binary_model(blob)
    skin = model.document[display_glb.SKINS][0]
    joints = skin[replay_gaze.JOINTS]
    centers = np.array([model.nodes[j][geometry.NODE_POSITION_FIELD] for j in joints])
    moved = transform(centers, centers, strength)
    inverse = model.read_accessor_values(skin[display_glb.INVERSE_BIND]).copy()
    for side, joint in enumerate(joints):
        model.nodes[joint][geometry.NODE_POSITION_FIELD] = moved[side].tolist()
        inverse[side, 12:15] -= moved[side] - centers[side]
    skin[display_glb.INVERSE_BIND] = model.append_accessor_values(
        inverse.reshape(2, 4, 4), geometry.GLB_MATRIX_FORMAT
    )

    def vector(a):
        return model.append_accessor_values(
            a, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    for index in PARTS:
        _, primitive, points, faces, _ = surface.read_part(model, index)
        options = dict(skin=index == 0, lashes=index >= 8)
        opened = transform(points, centers, strength, **options)
        normals = surface.calculate_vertex_normals(opened, faces)
        primitive[display_glb.ATTRIBUTES].update(
            POSITION=vector(opened), NORMAL=vector(normals)
        )
        for target in primitive.get(display_glb.TARGETS, []):
            old = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
            end = transform(points + old, centers, strength, **options)
            target.update(
                POSITION=vector(end - opened),
                NORMAL=vector(surface.calculate_vertex_normals(end, faces) - normals),
            )
    return display_glb.compact_model(model)


def from_reviews(root, strength=1.0):
    strength = replay_inner_brow.validate_strength(strength)
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.84 검수본이 필요합니다.")
    result = build(work_review.read_asset(root, item, work_review.MODEL), strength)
    replay_aperture.check_closed_lids(result)
    return result, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        eyeStrength=strength,
        blinkCheck=replay_lashes.verify_blink(result),
    )
