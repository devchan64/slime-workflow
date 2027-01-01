"""통합 두상의 미간 중심과 눈두덩 단면을 조절하고 얼굴 방향의 윤곽만 평가한다."""

import hashlib
import json
import numpy as np
from . import (
    depth_contours as dc,
    display_glb,
    geometry,
    surface,
    work_review,
    trial_review,
    head_sheet,
    replay_aperture as ap,
    replay_lashes as lash,
)

SOURCE = "replay-lidColor-r27.47"
DIGEST = "c3a7895916a9a244846d2eda5926148de00e77cf285616e674c0a870c8b294fa"
SIDE_SLOTS = {2: 1, 6: -1}
PROFILE = slice(120, 216)


def profile_error(reference, actual, direction):
    """뒤통수의 폭과 상관없이 화면 오른쪽(+1) 또는 왼쪽(-1) 끝점 오차를 픽셀로 반환한다."""
    if reference.shape != actual.shape or direction not in (-1, 1):
        raise ValueError("측면 마스크와 얼굴 방향을 확인하세요.")

    def edge(mask):
        if not mask.any(axis=1).all():
            raise ValueError("측면의 빈 행은 평가할 수 없습니다.")
        return np.argmax(mask[:, ::-direction], axis=1)

    return float(abs(edge(reference) - edge(actual)).mean())


def measure(blob, views, masks):
    p, f, _ = trial_review.assembled(blob)
    profiles = []
    for i, direction in SIDE_SLOTS.items():
        _, mask, _, _ = dc.rasterize(p, f, i, views[i])
        start = (len(mask) - head_sheet.SIZE) // 2
        profiles.append(
            profile_error(
                masks[i][PROFILE],
                mask[start : start + head_sheet.SIZE][PROFILE],
                direction,
            )
        )
    depth, _, _, _ = dc.rasterize(p, f, 0, views[0])
    patch = depth[start + 152 : start + 171, 234:286]
    steps = abs(np.diff(patch, axis=0))
    return dict(
        profilePx=profiles,
        step95Mm=float(np.percentile(steps, 95)),
        maxStepMm=float(steps.max()),
    )


def shape(p):
    x, y, z = p.T * 1000
    x = abs(x)
    smooth = ap.smooth
    field = (
        smooth((y - 840) / 5)
        * smooth((868 - y) / 12)
        * smooth((x - 14) / 14)
        * smooth((63 - x) / 12)
        * smooth((z - 38) / 19)
        * (np.arange(len(p)) < lash.SOCKET_START)
    )
    upper = 90 - 0.0058 * x**2
    lower = 78 - 0.009 * x**2
    target = lower + (upper - lower) / (1 + np.exp(np.clip((849 - y) / 2.2, -50, 50)))
    correction = 0.61 * field * (target - z)
    bridge = (
        np.exp(-((x / 9.5) ** 2))
        * smooth((z - 65) / 14)
        * smooth((y - 807) / 10)
        * smooth((889 - y) / 13)
    )
    correction += bridge * (
        -0.64 * np.exp(-(((y - 835) / 7) ** 2))
        - 0.24 * np.exp(-(((y - 820) / 6) ** 2))
        + 0.90 * np.exp(-(((y - 872) / 10) ** 2))
    )
    a = p.copy()
    a[:, 2] += correction * 0.001
    return a


def morph_normal_delta(points, faces, normals, offsets):
    """모프가 바꾼 면의 세 꼭짓점에서만 법선을 다시 계산한다. 이웃 면의 기여와 합산 순서를 유지한다."""
    displaced = np.flatnonzero(
        (offsets[:, 0] != 0) | (offsets[:, 1] != 0) | (offsets[:, 2] != 0)
    )
    delta = np.zeros_like(normals)
    if not len(displaced):
        return delta
    moved = np.zeros(len(points), dtype=bool)
    moved[displaced] = True
    affected = np.zeros_like(moved)
    affected[faces[moved[faces[:, 0]] | moved[faces[:, 1]] | moved[faces[:, 2]]]] = True
    neighborhood = faces[
        affected[faces[:, 0]] | affected[faces[:, 1]] | affected[faces[:, 2]]
    ]
    local = np.zeros_like(moved)
    local[neighborhood] = True
    indices = np.flatnonzero(local)
    mapping = np.empty(len(points), dtype=int)
    mapping[indices] = np.arange(len(indices))
    end = points[indices] + offsets[indices]
    updated = surface.calculate_vertex_normals(end, mapping[neighborhood])
    delta[affected] = updated[mapping[affected]] - normals[affected]
    return delta


def build(blob, sculpt=shape):
    model = geometry.parse_binary_model(blob)
    _, pr, p, f, _ = surface.read_part(model, 0)
    a = sculpt(p)

    def vec(v):
        return model.append_accessor_values(
            v, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    n = surface.calculate_vertex_normals(a, f)
    pr[display_glb.ATTRIBUTES].update(POSITION=vec(a), NORMAL=vec(n))
    for target in pr[display_glb.TARGETS]:
        offsets = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        target[geometry.VERTEX_NORMAL_FIELD] = vec(morph_normal_delta(a, f, n, offsets))
    return display_glb.compact_model(model)


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("r27.47 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("r27.47 원본을 확인하세요.")
    inputs = root / trial_review.INPUTS
    views = json.loads((inputs / trial_review.VIEWS).read_text())
    with np.load(inputs / trial_review.DEPTH / head_sheet.ARCHIVE) as data:
        masks = data[trial_review.MASK].astype(bool)
    blob = build(source)
    return blob, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        before=measure(source, views, masks),
        after=measure(blob, views, masks),
        blinkCheck=lash.verify_blink(blob),
    )
