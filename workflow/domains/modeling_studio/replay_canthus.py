"""눈구석 두 곳과 속눈썹 접촉선을 함께 이동하고 원화의 미간 깊이와 대조한다."""

import hashlib
import json
import numpy as np
from . import (
    display_glb,
    geometry,
    head_sheet,
    replay_aperture,
    replay_bridge_fit,
    replay_lashes,
    replay_socket_fit,
    surface,
    trial_review,
    work_review,
)

SOURCE = "replay-socketFit-r27.62"
DIGEST = "b7f406f906cd3b5be9e5a07bc6de8315a3f7f78fcb04668098190c2edc0d1d20"
LASH_PARTS = (8, 9)
LASH_RING_SIZE = 12
DEPTH_ERRORS = "bridgeErrors"


def displacements(points):
    """원래 두상 위치(m)에서 계산한다. 양쪽 눈꺼풀에 같은 공간 가중치를 쓴다."""
    x, y, z = points.T * 1000
    smooth = replay_aperture.smooth
    inner = (
        smooth((abs(x) - 13) / 7)
        * smooth((29 - abs(x)) / 8)
        * smooth((y - 815) / 9)
        * smooth((840 - y) / 9)
        * smooth((z - 59) / 8)
        * smooth((76 - z) / 7)
    )
    outer = (
        -0.001
        * np.sign(x)
        * np.exp(-(((abs(x) - 56) / 6) ** 2) - ((y - 830) / 8) ** 2)
        * smooth((z - 42) / 9)
    )
    delta = 0.001 * np.stack(
        [0.65 * np.sign(x) * inner, np.zeros_like(x), -0.45 * inner], axis=1
    )
    return 0.4 * outer, delta


def move_part(model, part, outer_x, inner):
    """기존 모프 변위를 유지해 개폐 양 끝에서 뿌리 오프셋을 보존한다."""
    _, primitive, points, faces, _ = part

    def vector(values):
        return model.append_accessor_values(
            values, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    moved = points.copy()
    moved[:, 0] += outer_x
    moved += inner
    normals = surface.calculate_vertex_normals(moved, faces)
    primitive[display_glb.ATTRIBUTES].update(
        POSITION=vector(moved), NORMAL=vector(normals)
    )
    for target in primitive[display_glb.TARGETS]:
        end = moved + model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        target[geometry.VERTEX_NORMAL_FIELD] = vector(
            surface.calculate_vertex_normals(end, faces) - normals
        )
    return moved


def build(source):
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("r27.62 원본 해시를 확인하세요.")
    return apply_generated(source)


def apply_generated(source):
    """상위 제작 경로가 입력을 검증한 동일 안면 구조에 적용한다."""
    model = geometry.parse_binary_model(source)
    head = surface.read_part(model, 0)
    outer_x, inner = displacements(head[2])
    move_part(model, head, outer_x, inner)
    for side, index in enumerate(LASH_PARTS):
        roots = replay_lashes.upper_indices(side)
        move_part(
            model,
            surface.read_part(model, index),
            np.repeat(outer_x[roots], LASH_RING_SIZE),
            np.repeat(inner[roots], LASH_RING_SIZE, axis=0),
        )
    return display_glb.compact(model.serialize_binary_model())


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.62 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    result = build(source)
    inputs = root / trial_review.INPUTS
    views = json.loads((inputs / trial_review.VIEWS).read_text())

    def skin(blob):
        return surface.read_part(geometry.parse_binary_model(blob, readonly=True), 0)[
            2:4
        ]

    before, faces = skin(source)
    after, _ = skin(result)
    report = dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=replay_lashes.verify_blink(result),
    )
    with np.load(inputs / trial_review.DEPTH / head_sheet.ARCHIVE) as sheet:
        reference = sheet[trial_review.RGB]
        report[DEPTH_ERRORS] = replay_bridge_fit.measure(
            before, before, after, faces, views, sheet
        )
    report[replay_socket_fit.METRICS] = dict(
        before=replay_socket_fit.measure(source, views, reference),
        after=replay_socket_fit.measure(result, views, reference),
    )
    return result, report
