"""통합 검수본에서 시선 방향을 유지하면서 눈 간격과 개폐 폭을 함께 변경한다."""

import hashlib
import numpy as np
from . import (
    topology,
    display_glb,
    geometry,
    replay_gaze,
    replay_lashes,
    surface,
    work_review,
)

SOURCE = "replay-earGraft-r27.41"
DIGEST = "5ec84a9db4de28785bc8c113bdf308a405cc88c6d1ad3941f0730f200499b22a"
SHIFT = 0.00265
LIFT_MM = 4.8


def smooth(t):
    t = np.clip(t, 0, 1)
    return t * t * (3 - 2 * t)


def warp(p, lift=LIFT_MM):
    """고정된 r27.41 좌표계에서 열린 상태와 닫힌 상태에 같은 변형을 적용한다."""
    x, y, z = p.T * 1000
    x = abs(x)
    w = (
        smooth((x - 20) / 10)
        * smooth((58 - x) / 16)
        * smooth((z - 43) / 16)
        * smooth((851 - y) / 12)
        * smooth((y - 810) / 10)
    )
    result = p.copy()
    result[:, 1] += (
        w
        * (lift * smooth((y - 829.68) / 4.1) - 1.35 * smooth((829.68 - y) / 5.5))
        * 0.001
    )
    result[:, 0] += (
        np.sign(p[:, 0])
        * SHIFT
        * smooth(x / 13)
        * smooth((69 - x) / 16)
        * smooth((z - 5) / 18)
        * smooth((y - 789) / 20)
        * smooth((872 - y) / 21)
    )
    return result


def build(source):
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("검증된 r27.41 통합 원본이 필요합니다.")
    return apply_generated(source)


def apply_generated(source):
    """검증된 생성 파이프라인 안에서만 같은 정점 배치에 적용한다."""
    saved = geometry.parse_binary_model(source)
    _, pr, v, _, _ = surface.read_part(saved, 0)
    deltas = [
        saved.read_accessor_values(t[geometry.VERTEX_POSITION_FIELD])
        for t in pr[display_glb.TARGETS][:2]
    ]

    def vector(a):
        return saved.append_accessor_values(
            a, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    def update(i, rest, targets):
        _, primitive, _, faces, _ = surface.read_part(saved, i)
        n = surface.calculate_vertex_normals(rest, faces)
        primitive[display_glb.ATTRIBUTES].update(
            POSITION=vector(rest), NORMAL=vector(n)
        )
        for rec, end in zip(primitive.get(display_glb.TARGETS, []), targets):
            rec.update(
                POSITION=vector(end - rest),
                NORMAL=vector(surface.calculate_vertex_normals(end, faces) - n),
            )

    a = warp(v)
    b = [warp(v + t) for t in deltas]
    update(0, a, b)
    skin = saved.document[display_glb.SKINS][0]
    inv = saved.read_accessor_values(skin[display_glb.INVERSE_BIND]).copy()
    for side, idx in enumerate(skin[replay_gaze.JOINTS]):
        offset = (1 - 2 * side) * SHIFT
        saved.nodes[idx][geometry.NODE_POSITION_FIELD][0] += offset
        inv[side, 12] -= offset
        update(1 + side, surface.read_part(saved, 1 + side)[2] + [offset, 0, 0], [])
    skin[display_glb.INVERSE_BIND] = saved.append_accessor_values(
        inv.reshape(2, 4, 4), geometry.GLB_MATRIX_FORMAT
    )
    for side, end in enumerate(b):
        idx = replay_lashes.upper_indices(side)
        start = replay_lashes.strip(a[idx] * 1000, 0, 1 - 2 * side)[0]
        closed = replay_lashes.strip(end[idx] * 1000, 1, 1 - 2 * side)[0]
        update(8 + side, start, [closed])
    return display_glb.compact(saved.serialize_binary_model())


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("같은 프로젝트의 r27.41 통합 검수본이 필요합니다.")
    result = build(work_review.read_asset(root, item, work_review.MODEL))
    check_closed_lids(result)
    return result, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=replay_lashes.verify_blink(result),
    )


def check_closed_lids(blob):
    """GLB 단정도 저장 후 양쪽 안쪽 눈구석의 접촉면이 뒤집히지 않는지 검사한다."""
    model = geometry.parse_binary_model(blob, readonly=True)
    _, primitive, points, faces, _ = surface.read_part(model, 0)
    closed = points + sum(
        model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        for target in primitive[display_glb.TARGETS][:2]
    )
    x, y, z = closed.T
    corners = (abs(abs(x) - 0.021) < 0.006) & (abs(y - 0.826) < 0.004) & (z > 0.063)
    local = faces[corners[faces].any(axis=1)]
    if not len(local) or topology.self_intersections(closed, local)["count"]:
        raise ValueError("눈을 감은 상태의 안쪽 눈구석 면을 확인하세요.")
