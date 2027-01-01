"""r27.42의 폐안 위치와 시선 축을 유지하며 위 눈꺼풀과 속눈썹을 다듬는다."""

import hashlib
import numpy as np
from . import (
    appearance,
    display_glb,
    geometry,
    replay_aperture,
    replay_lashes as lash,
    surface,
    work_review,
)

SOURCE = "replay-aperture-r27.42"
DIGEST = "f7e491b595746a51bf033bf6ef8e155a5cb009c696649f4ce8d1f391a0483936"


def build(source):
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("r27.42 눈 간격 검수본의 해시를 확인하세요.")
    return apply_generated(source)


def apply_generated(source):
    """검증된 생성 파이프라인 안에서만 같은 정점 배치에 적용한다."""
    model = geometry.parse_binary_model(source)
    _, pr, v, _, _ = surface.read_part(model, 0)

    def vec(a):
        return model.append_accessor_values(
            a, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    color = appearance.VERTEX_COLOR_FIELD
    x, y, z = v.T * 1000
    smooth = replay_aperture.smooth
    factor = (
        smooth((y - 829) / 5)
        * smooth((849 - y) / 8)
        * smooth((abs(x) - 15) / 9)
        * smooth((62 - abs(x)) / 10)
        * smooth((z - 48) / 14)
    )
    opened = v.copy()
    opened[:, 1] -= 0.001 * factor * (1.65 + 1.65 * np.exp(-(((abs(x) - 49) / 7) ** 2)))
    _, _, _, f, _ = surface.read_part(model, 0)
    normal = surface.calculate_vertex_normals(opened, f)
    pr[display_glb.ATTRIBUTES].update(POSITION=vec(opened), NORMAL=vec(normal))
    for side, target in enumerate(pr[display_glb.TARGETS][:2]):
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        end = opened + delta
        # 각 눈의 닫힌 끝점은 원본에 고정하고 반대쪽은 열린 위치를 유지한다.
        own = x * (1 - 2 * side) > 0
        end[own] = v[own] + delta[own]
        target.update(
            POSITION=vec(end - opened),
            NORMAL=vec(surface.calculate_vertex_normals(end, f) - normal),
        )
    v = opened
    colors = model.read_accessor_values(pr[display_glb.ATTRIBUTES][color]).copy()
    for side in range(2):
        idx = lash.upper_indices(side)
        start = lash.LID_START + side * lash.LID_ROWS * lash.RING_SIZE
        grid = start + np.arange(lash.LID_ROWS * lash.RING_SIZE).reshape(
            lash.LID_ROWS, -1
        )
        t = np.linspace(0, 1, 16)[:, None, None]
        arc = np.arange(lash.RING_SIZE) * 2 * np.pi / lash.RING_SIZE
        upper = np.clip(0.55 + 0.85 * np.cos(arc), 0, 1)[None, :, None]
        contact = t**3 * (0.55 + 0.45 * upper)
        crease = np.exp(-(((t - 0.36) / 0.105) ** 2)) * upper
        highlight = np.exp(-(((t - 0.62) / 0.16) ** 2))
        rgb = 255 * colors[grid[:16]] ** (1 / 2.2)
        rgb += highlight * [9, 7, 5] - crease * [14, 21, 16] - contact * [35, 40, 33]
        colors[grid[:16]] = (np.clip(rgb, 0, 255) / 255) ** 2.2
        _, lp, _, faces, _ = surface.read_part(model, 8 + side)
        delta = model.read_accessor_values(
            pr[display_glb.TARGETS][side][geometry.VERTEX_POSITION_FIELD]
        )
        style = lash.LashStyle(1.32, 1.16, 0.56, 3.2)

        def shape(closed):
            a = lash.strip(
                (v[idx] + closed * delta[idx]) * 1000, closed, 1 - 2 * side, style
            )[0]
            ring = a.reshape(len(idx), 12, 3)
            u = np.linspace(0, 1, len(idx))[:, None]
            extension = np.r_[np.linspace(0, 1, 6), np.linspace(1, 0, 6)]
            ring[:, :, 1] += (1 - closed) * 0.0024 * u**3 * extension
            ring[:, :, 2] += 0.0017 * u**3 * extension
            return a

        a, b = shape(0), shape(1)
        n = surface.calculate_vertex_normals(a, faces)
        lp[display_glb.ATTRIBUTES].update(POSITION=vec(a), NORMAL=vec(n))
        lp[display_glb.TARGETS][0].update(
            POSITION=vec(b - a),
            NORMAL=vec(surface.calculate_vertex_normals(b, faces) - n),
        )
    pr[display_glb.ATTRIBUTES][color] = vec(colors)
    return display_glb.compact(model.serialize_binary_model())


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("같은 프로젝트의 r27.42 눈 간격 검수본이 필요합니다.")
    blob = build(work_review.read_asset(root, item, work_review.MODEL))
    replay_aperture.check_closed_lids(blob)
    return blob, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        blinkCheck=lash.verify_blink(blob),
    )
