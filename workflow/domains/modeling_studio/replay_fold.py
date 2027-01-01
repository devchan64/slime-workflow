"""r27.1 정면 원화의 눈꺼풀 경계 표본으로 r27.44의 양쪽 윗눈꺼풀을 조정한다."""

import hashlib
import json
import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import gaussian_filter1d
from . import (
    appearance,
    geometry,
    surface,
    display_glb,
    work_review,
    trial_review,
    replay_aperture as ap,
    replay_lashes as lash,
    depth_contours as dc,
)

SOURCE = "replay-eyeliner-r27.44"
DIGEST = "7b6dbce6955e5865fcf11b59a08da76fc812444da7712f104b81116ddd92e7e4"
CAMERA_HASH = "efd01a3a3e85d9ccc10b40434413b01f2e61e2f85a80dcc845162440f8de512e"
# 414px 원화에서 화면 오른쪽 눈의 안쪽부터 눈꼬리까지 수동 표본화한 경계.
xg = np.array(
    [
        239,
        241,
        244,
        247,
        250,
        254,
        258,
        262,
        266,
        270,
        274,
        278,
        282,
        286,
        289,
        292,
        294,
        296,
        298,
        299,
    ]
)
bottom = PchipInterpolator(
    xg,
    [
        194,
        192,
        188,
        185,
        183,
        181,
        180,
        179.7,
        179.4,
        179.4,
        179.9,
        180.5,
        182,
        184,
        187,
        190,
        189,
        188,
        187,
        186,
    ],
)
top = PchipInterpolator(
    xg,
    [
        193,
        190,
        185,
        181.5,
        179,
        176.5,
        175,
        174,
        173.6,
        173.5,
        173.6,
        174,
        175,
        176.4,
        178.1,
        180,
        181.5,
        183,
        185,
        186,
    ],
)


def samples(a, view):
    return dc.project(a, 0, view)[:, :2].reshape(56, 12, 2) - [0, 103]


def fit_rim(source, view):
    model = geometry.parse_binary_model(source)

    def vec(a):
        return model.append_accessor_values(
            a, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    _, pr, v, f, _ = surface.read_part(model, 0)
    root = lash.upper_indices(0)
    ref = samples(surface.read_part(model, 8)[2], view)
    x, y = ref[:, 0].T
    dx = -1.65 * np.exp(-((np.arange(len(x)) / 6) ** 2))
    lift = gaussian_filter1d(
        (y - bottom(x + dx))
        * np.interp(
            np.arange(56),
            [0, 6, 15, 30, 45, 52, 55],
            [0.05, 0.6, 0.82, 0.88, 0.65, 0.5, 0.5],
        ),
        1.45,
    )
    arch = PchipInterpolator(
        np.r_[12, 19, v[root, 0] * 1000, 61, 70], np.r_[0, 0, lift, 0, 0]
    )
    a = v.copy()
    x, y, z = a.T * 1000
    gate = (
        ap.smooth((y - 823) / 7) * ap.smooth((854 - y) / 11) * ap.smooth((z - 44) / 9)
    )
    a[:, 1] += gate * arch(np.clip(abs(x), 12, 70)) * 0.00065
    a[:, 0] += (
        np.sign(x)
        * np.exp(-(((abs(x) - 22) / 3) ** 2))
        * ap.smooth((y - 818) / 8)
        * ap.smooth((843 - y) / 10)
        * ap.smooth((z - 50) / 12)
        * (-0.0012)
    )

    def update(part, p, t, faces):
        n = surface.calculate_vertex_normals(p, faces)
        part[display_glb.ATTRIBUTES].update(POSITION=vec(p), NORMAL=vec(n))
        for target, closed in zip(part[display_glb.TARGETS], t):
            target.update(
                POSITION=vec(closed - p),
                NORMAL=vec(surface.calculate_vertex_normals(closed, faces) - n),
            )

    ends = []
    for side in range(2):
        delta = model.read_accessor_values(
            pr[display_glb.TARGETS][side][geometry.VERTEX_POSITION_FIELD]
        )
        end = a + delta
        own = x * (1 - 2 * side) > 0
        end[own] = v[own] + delta[own]
        ends.append(end)
        _, lp, p, faces, _ = surface.read_part(model, 8 + side)
        closed = p + model.read_accessor_values(
            lp[display_glb.TARGETS][0][geometry.VERTEX_POSITION_FIELD]
        )
        ring = p.copy().reshape(56, 12, 3)
        idx = lash.upper_indices(side)
        ring += (a[idx] - v[idx])[:, None, :]
        s = np.r_[np.linspace(0, 1, 6), np.linspace(1, 0, 6)]
        if side == 0:
            u, w = samples(ring.reshape(-1, 3), view)[:, 6].T
            corr = gaussian_filter1d(w - top(u), 0.9) * 0.00065
        u0 = np.linspace(0, 1, 56)[:, None]
        ring[:, :, 2] += 0.0012 * u0**2 * s
        ring[:, :, 0] += (1 - 2 * side) * 0.0012 * u0**6 * s
        ring[:, :, 1] += 0.0013 * u0**4 * s
        ring[:, :, 1] += (
            0.00065 * (2 * (np.arange(12) > 5) - 1) * np.sin(s * np.pi) * u0
        )
        ring[:, :, 1] += corr[:, None] * s
        update(lp, ring.reshape(-1, 3), [closed], faces)
    update(pr, a, ends, f)
    return display_glb.compact(model.serialize_binary_model())


def sculpt_fold(blob):
    """윗눈꺼풀 외피에만 접힘선과 밝은 가장자리를 만들고 안와 내부와 안구를 보존한다."""
    model = geometry.parse_binary_model(blob)
    _, pr, p, f, _ = surface.read_part(model, 0)
    color = appearance.VERTEX_COLOR_FIELD
    c = model.read_accessor_values(pr[display_glb.ATTRIBUTES][color]).copy()
    x, y, z = p.T * 1000
    u = 207 + abs(x) * 1.534
    screen = 310 - 0.27 - 103 - (y - 820) * 1.534
    guide = PchipInterpolator(
        [238, 243, 248, 254, 259, 268, 276, 282, 290, 298, 302],
        [187, 179, 174, 170.8, 169, 168, 168.5, 170, 174.5, 182, 187],
    )
    dist = screen - guide(np.clip(u, 238, 302))
    use = (
        (abs(dist) < 6)
        & (u > 239)
        & (u < 301)
        & (z > 41)
        & (np.arange(len(x)) < lash.SOCKET_START)
    )
    i = np.flatnonzero(use)
    d = dist[i]
    w = (
        ap.smooth((u[i] - 239) / 13)
        * ap.smooth((301 - u[i]) / 14)
        * ap.smooth((z[i] - 41) / 10)
    )
    crease = np.exp(-(((d + 0.2) / 1.36) ** 2)) * w
    ridge = np.exp(-(((d - 2.55) / 1.9) ** 2)) * w
    rgb = 255 * c[i] ** (1 / 2.2)
    c[i] = (
        np.clip(
            rgb - crease[:, None] * [33, 44, 35] + ridge[:, None] * [9, 17, 13], 0, 255
        )
        / 255
    ) ** 2.2
    a = p.copy()
    a[i, 2] += 0.00024 * ridge - 0.00039 * crease

    def vec(v):
        return model.append_accessor_values(
            v, geometry.GLB_VECTOR_FORMAT, include_value_bounds=True
        )

    n = surface.calculate_vertex_normals(a, f)
    pr[display_glb.ATTRIBUTES][color] = vec(c)
    pr[display_glb.ATTRIBUTES].update(POSITION=vec(a), NORMAL=vec(n))
    for target in pr[display_glb.TARGETS]:
        end = a + model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        target[geometry.VERTEX_NORMAL_FIELD] = vec(
            surface.calculate_vertex_normals(end, f) - n
        )
    return display_glb.compact(model.serialize_binary_model())


def errors(blob, view):
    model = geometry.parse_binary_model(blob, readonly=True)
    pixels = samples(surface.read_part(model, 8)[2], view)
    x, y = pixels[:, 0].T
    u, w = pixels[:, 6].T
    return dict(
        rootPx=float(abs(y - bottom(x)).mean()), tipPx=float(abs(w - top(u)).mean())
    )


def from_reviews(root):
    item = work_review.entries(root).get(SOURCE)
    if not item:
        raise ValueError("등록된 r27.44 아이라인 검수본이 필요합니다.")
    source = work_review.read_asset(root, item, work_review.MODEL)
    cameras = (root / trial_review.INPUTS / trial_review.VIEWS).read_bytes()
    if (
        hashlib.sha256(source).hexdigest() != DIGEST
        or hashlib.sha256(cameras).hexdigest() != CAMERA_HASH
    ):
        raise ValueError("두상 또는 정면 카메라가 경계 표본과 다릅니다.")
    view = json.loads(cameras)[0]
    blob = sculpt_fold(fit_rim(source, view))
    ap.check_closed_lids(blob)
    return blob, dict(
        stages=[dict(reviewId=SOURCE, sha256=DIGEST)],
        before=errors(source, view),
        after=errors(blob, view),
        blinkCheck=lash.verify_blink(blob),
    )
