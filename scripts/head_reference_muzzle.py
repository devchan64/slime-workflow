"""r27.201의 콧방울과 입술 접촉선을 대칭 보정하고 피부와 구강 안쪽의 색을 분리한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.spatial import cKDTree

from scripts import head_material_review as materials
from scripts import head_reference_eyes as eyes
from scripts.head_reference_brows import appearance, display_glb, fit, geometry, surface
from workflow.domains.modeling_studio import replay_mouth

SOURCE_HASH = "a09a0db398443636a26cd8db992a025ceb4867664b7000cc50601ddc9ed870ca"
RINGS = 12
CENTER = 768.5


def nasal_profile(h, y):
    """콧방울은 코끝 옆으로 둥글게 올리고 아래쪽 비공 경계에 얕은 홈을 둔다."""
    wing = np.exp(-(((h - 11) / 3.7) ** 2) - ((y - 791.5) / 4.2) ** 2)
    arch = 790.2 - 0.13 * (h - 7.8) ** 2
    opening = np.exp(-(((h - 7.8) / 2.9) ** 4) - ((y - arch) / 1.15) ** 2)
    return wing, opening


def sculpt(points):
    x, y, z = points.T * 1000
    h = abs(x)
    s = fit.smooth
    skin = s((z - 68) / 12)
    wing, opening = nasal_profile(h, y)
    lip = s((28 - h) / 8) * s((12 - abs(y - CENTER)) / 6) * skin
    q = points.copy()
    q[:, 2] += 0.001 * skin * (2.3 * wing - 0.95 * opening)
    q[:, 1] += (
        0.001
        * lip
        * (0.83 * (np.minimum(h / 20, 1) ** 3) - 0.16 * np.exp(-((h / 5) ** 2)))
    )
    q[:, 2] += (
        0.001
        * lip
        * (
            0.74 * np.exp(-(((y - 770) / 2.6) ** 2))
            - 0.4 * np.exp(-(((y - 765) / 2.9) ** 2))
        )
    )
    grid = np.arange(eyes.LID_END, len(points) - 1).reshape(
        RINGS + len(replay_mouth.SECTIONS), -1
    )
    height = y[grid[0]] - CENTER
    seal = s(height / 5)
    tip = np.r_[s(np.linspace(0, 1, 12)), 0.25]
    q[grid[:13], 2] += 0.00055 * tip[:, None] * seal
    q[grid[:13], 1] -= 0.000065 * tip[:, None] * seal
    return eyes.symmetric_offsets(points, q)


def paint(points, base):
    x, y, z = points.T * 1000
    _, opening = nasal_profile(abs(x), y)
    tint = base.copy() ** (1 / 2.2)
    tint *= 1 - 0.47 * (opening * fit.smooth((z - 84) / 7))[:, None]
    grid = np.arange(eyes.LID_END, len(points) - 1).reshape(
        RINGS + len(replay_mouth.SECTIONS), -1
    )
    upper = y[grid[0]] > CENTER
    t = np.linspace(0, 1, RINGS)[:, None]
    shade = np.where(upper[:, None], [245, 151, 92], [250, 158, 110]) / 255
    mix = fit.smooth((t - 0.05) / 0.62)[:, :, None]
    face = grid[:RINGS]
    tint[face] = (1 - mix) * tint[face] + mix * shade
    seam = fit.smooth((t - 0.77) / 0.23)[:, :, None]
    tint[face] = (1 - seam) * tint[face] + seam * np.array([148, 68, 38]) / 255
    tint[grid[RINGS:]] = np.array([100, 37, 30]) / 255
    tint[-1] = tint[grid[-1, 0]]
    return tint**2.2


REFINE_HASH = "f5077a5e34240ac57264a50a7188ee12ac4ccfa71677936c47537798ecbdef9f"
REFINE_OPTION = "--refine"


def fair_nose(points):
    """정면 피부 표본의 국소 이차 곡면을 사용해 중심선의 불규칙한 깊이를 완화한다."""
    x, y, z = points.T
    s = fit.smooth
    weight = s((9 - abs(x)) / 5) * s((y - 775) / 3) * s((807 - y) / 7) * s((z - 83) / 6)
    weight *= 1 - 0.9 * s((abs(x) - 3) / 3) * s((5 - abs(y - 790)) / 3)
    samples = np.flatnonzero((abs(x) < 15) & (y > 771) & (y < 812) & (z > 83))
    tree = cKDTree(points[samples, :2])
    result = points.copy()
    for i in np.flatnonzero(weight > 0):
        ids = samples[tree.query_ball_point(points[i, :2], 4.5)]
        dx, dy = (points[ids, :2] - points[i, :2]).T
        basis = np.column_stack([np.ones(len(ids)), dx, dy, dx * dy, dx**2, dy**2])
        w = np.maximum(0, 1 - (dx**2 + dy**2) / 20.25) ** 2
        coef, _, rank, _ = np.linalg.lstsq(basis * w[:, None], z[ids] * w, rcond=None)
        if rank == 6:
            result[i, 2] += weight[i] * 0.88 * (coef[0] - z[i])
    return result


def refine_closed(points):
    """겉입술을 고정한 채 안쪽 세 고리를 완만하게 들어 올려 정면 치아 노출을 막는다."""
    q = fair_nose(points * 1000)
    grid = np.arange(eyes.LID_END, len(q) - 1).reshape(
        RINGS + len(replay_mouth.SECTIONS), -1
    )
    taper = fit.smooth((20 - abs(q[grid[RINGS - 1], 0])) / 6)
    q[grid[RINGS : RINGS + 3], 1] += 1.8 * np.array([1, 0.8, 0.4])[:, None] * taper
    return eyes.symmetric_offsets(points, q / 1000)


PROFILE_OPTION = "--fit-profile"
PROFILE_HASH = "1f33d342ea0992ecfc89756fb5d6cf3954083a1fe36e2e57a753895046d4a8fe"
HEIGHTS_MM = (748, 757, 765, 769, 775, 778, 782, 784, 788, 793, 797, 803, 813)
DEPTH_MM = (
    0,
    -0.551,
    -1.607,
    -0.625,
    1.317,
    0.185,
    -1.322,
    -1.803,
    0.030,
    -0.041,
    0.136,
    0.142,
    0,
)


def fit_profile(points, depth=DEPTH_MM):
    """양쪽 측면에서 맞춘 높이별 전후 변위를 중앙부에 적용하고 깊은 구강과 볼은 고정한다."""
    x, y, z = points.T * 1000
    s = fit.smooth
    weight = (
        s((26 - abs(x)) / 18) * s((z - 69) / 13) * s((y - 748) / 10) * s((813 - y) / 9)
    )
    q = points.copy()
    q[:, 2] += 0.001 * weight * PchipInterpolator(HEIGHTS_MM, depth)(y)
    return q


FAIR_OPTION = "--fair-lips"
FAIR_HASH = "b749cea1fa7427e0ea80a942e5fb6ee7f6b8dde1dd49962cf7414c6a607a4fba"


def fair_lips(points, strength=0.78, wing_height=1.45):
    """입술 안쪽과 절개선을 제외하고 위아래 피부를 따로 곡면에 맞춘다."""
    xyz = points * 1000
    x, y, z = xyz.T
    h = abs(x)
    s = fit.smooth
    grid = np.arange(eyes.LID_END, len(points) - 1).reshape(
        RINGS + len(replay_mouth.SECTIONS), -1
    )
    weight = (
        s((h - 2) / 6)
        * s((32 - h) / 8)
        * s((y - 750) / 9)
        * s((784 - y) / 8)
        * s((z - 66) / 10)
    )
    weight[grid[RINGS - 1 :]] = 0
    weight[grid[: RINGS - 1]] *= s(np.linspace(1, 0.08, RINGS - 1))[:, None]
    outer = (h < 38) & (y > 745) & (y < 790) & (z > 64)
    outer[grid[RINGS:]] = False
    upper = y > CENTER + 0.7 * (h / 20) ** 2
    upper[grid[:RINGS]] = y[grid[0]] > CENTER
    result = xyz.copy()
    for side in (upper, ~upper):
        samples = np.flatnonzero(outer & side)
        tree = cKDTree(xyz[samples, :2])
        for i in np.flatnonzero((weight > 0) & side):
            ids = samples[tree.query_ball_point(xyz[i, :2], 5.5)]
            dx, dy = (xyz[ids, :2] - xyz[i, :2]).T
            w = np.maximum(0, 1 - (dx**2 + dy**2) / 5.5**2) ** 2
            basis = np.column_stack([np.ones(len(ids)), dx, dy, dx * dy, dx**2, dy**2])
            coef, _, rank, _ = np.linalg.lstsq(
                basis * w[:, None], z[ids] * w, rcond=None
            )
            if rank == 6:
                result[i, 2] += (
                    strength * weight[i] * np.clip(coef[0] - z[i], -0.9, 0.9)
                )
    wing = np.exp(-(((h - 11.8) / 3.35) ** 2) - ((y - 790.6) / 3.9) ** 2)
    result[:, 2] += (
        wing_height
        * wing
        * s((h - 4) / 4)
        * s((z - 78) / 9)
        * s((y - 779) / 6)
        * s((804 - y) / 6)
    )
    return eyes.symmetric_offsets(points, result / 1000)


RELAX_OPTION = "--relax-nose"
RELAX_HASH = "00824cfa487530557c476870961a4df475d492a72f7044d9d99d3771815ad306"


def relax_nose(points, faces, steps):
    """접힌 인중은 작은 단계마다 방향을 확인한다. 완료 시 정면 투영의 뒤집힘도 검사한다."""
    from scipy.sparse import csr_matrix

    p = points * 1000
    x, y, z = p.T
    s = fit.smooth
    phil = s((9 - abs(x)) / 4) * s((y - 775) / 4) * s((787 - y) / 3) * s((z - 83) / 6)
    wing = (
        s((abs(x) - 1.8) / 3)
        * s((19 - abs(x)) / 4)
        * s((y - 785) / 4)
        * s((801 - y) / 5)
        * s((z - 83) / 6)
    )
    reflect = np.array([-1.0, 1.0, 1.0])
    distance, pair = cKDTree(p).query(p * reflect)
    if distance.max() > 1e-6 or not np.array_equal(pair[pair], np.arange(len(p))):
        raise ValueError("대칭 정점 쌍이 필요합니다.")
    a, b = faces.ravel(), np.roll(faces, 1, 1).ravel()
    graph = csr_matrix((np.ones(len(a)), (a, b)), shape=(len(p), len(p)))
    graph = graph.multiply(1 / np.maximum(1, graph.sum(axis=1).A)).tocsr()
    q = p.copy()
    for weight, count, gain in [(phil, 90, 0.45), (wing, 6, 0.4)]:
        active = np.flatnonzero(weight > 0)
        local = faces[(weight[faces] > 0).any(1)]
        rows = graph[active]
        for _ in range(count):
            delta = np.zeros_like(p)
            delta[active] = weight[active, None] * (rows @ q - q[active])
            delta = (delta[active] + delta[pair[active]] * reflect) / 2
            candidate = q.copy()
            for scale in (gain, 0.2, 0.1, 0.05, 0.02, 0.01, 0.005, 0.001):
                candidate[active] = q[active] + scale * delta
                try:
                    fit.region_transfer.verify(q, candidate, local, [])
                except ValueError:
                    continue
                break
            else:
                raise ValueError("안전하게 이동할 수 없는 삼각형이 있습니다.")
            steps.append((active, rows, scale * weight[active, None]))
            q = candidate
    a, b, c = q[faces[(phil[faces] > 0).any(1)]].transpose(1, 0, 2)
    if np.any(np.cross(b - a, c - a)[:, 2] <= 0):
        raise ValueError("인중 정면에 접힌 면이 있습니다.")
    x, y, z = q.T
    correction = 0.6 * np.exp(-(((y - 783.7) / 2.4) ** 2)) + 0.32 * np.exp(
        -(((y - 781) / 1.3) ** 2)
    )
    before = q.copy()
    q[:, 2] -= (
        correction
        * s((9 - abs(x)) / 5)
        * s((z - 83) / 6)
        * s((y - 776) / 3)
        * s((791 - y) / 3)
    )
    fit.region_transfer.verify(before, q, faces, [])
    return q / 1000


def transfer(values, steps):
    """재배치된 인중의 표정 변위와 하악 웨이트를 동일한 순서로 보간한다."""
    result = values.copy()
    for active, rows, weight in steps:
        result[active] += weight * (rows @ result - result[active])
    return result


def build(data, refine=False, profile=False, fair=False, relax=False):
    if hashlib.sha256(data).hexdigest() != (
        RELAX_HASH
        if relax
        else FAIR_HASH
        if fair
        else PROFILE_HASH
        if profile
        else REFINE_HASH
        if refine
        else SOURCE_HASH
    ):
        raise ValueError("선택한 입술 단계의 원본을 확인하세요.")
    model = geometry.parse_binary_model(data)
    part = surface.read_part(model, 0)
    _, prim, p, f, _ = part
    steps = []
    q = (
        relax_nose(p, f, steps)
        if relax
        else fair_lips(fair_lips(p, wing_height=0), strength=0.85, wing_height=1.45)
        if fair
        else fit_profile(p)
        if profile
        else refine_closed(p)
        if refine
        else sculpt(p)
    )
    if not relax:
        fit.region_transfer.verify(p, q, f, [])
    surface.write_part(model, part, q, f)
    attrs = prim[display_glb.ATTRIBUTES]
    field = appearance.VERTEX_COLOR_FIELD
    if not refine and not profile and not fair and not relax:
        attrs[field] = model.append_accessor_values(
            paint(p, model.read_accessor_values(attrs[field])),
            geometry.GLB_VECTOR_FORMAT,
        )
    if relax:
        weights = transfer(
            model.read_accessor_values(attrs[geometry.VERTEX_WEIGHT_FIELD]), steps
        )
        attrs[geometry.VERTEX_WEIGHT_FIELD] = model.append_accessor_values(
            weights, geometry.GLB_QUATERNION_FORMAT
        )
    normals = surface.calculate_vertex_normals(q, f)
    for target in prim[display_glb.TARGETS]:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        if relax:
            delta = transfer(delta, steps)
            target[geometry.VERTEX_POSITION_FIELD] = model.append_accessor_values(
                delta, geometry.GLB_VECTOR_FORMAT
            )
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            surface.calculate_vertex_normals(q + delta, f) - normals,
            geometry.GLB_VECTOR_FORMAT,
        )
    return display_glb.compact_model(model)


MOUTH_CROPS = ((0, 207), (1, 285), (7, 129))
TEETH_PARTS = (3, 5)
ZOOM = 4
TEETH_REPORT = "teeth-visibility.json"


def tooth_exposure(data, views):
    """중립 상태에서 치아의 실제 가시 면적만 4배 해상도로 측정한다. 구강 틈의 폐쇄 여부는 별개다."""
    model = geometry.parse_binary_model(data, readonly=True)
    p, faces, _, _, labels = materials.assemble(model)
    results = []
    for slot, x in MOUTH_CROPS:
        origin, axes = eyes.ear.review.camera(slot, views)
        projected = p @ axes.T + origin
        projected[:, :2] = (projected[:, :2] - [x - 50, 264] + 0.5) * ZOOM - 0.5
        ids, _ = appearance.visible_triangle_samples(projected, faces)
        crop = ids[: 40 * ZOOM, : 100 * ZOOM]
        visible = crop[crop >= 0]
        area = np.isin(labels[visible], TEETH_PARTS).sum() / ZOOM**2
        results.append({"slot": slot, "teethPx2": float(area)})
    return results


PROFILE_BANDS = {
    "nose": slice(225, 265),
    "philtrum": slice(265, 272),
    "lips": slice(272, 300),
}
PROFILE_REPORT = "profile-errors.json"


def profile_errors(reference, actual, right):
    """원화와 같은 행의 전체 외곽을 대조한다. 빈 행을 0px 오차로 처리하지 않는다."""
    results = {}
    for name, band in PROFILE_BANDS.items():
        edges = []
        for mask in (reference, actual):
            rows = mask[band]
            if len(rows) != band.stop - band.start or not rows.any(axis=1).all():
                raise ValueError("코와 입술 윤곽에 누락된 행이 있습니다.")
            edges.append((rows[:, ::-1] if right else rows).argmax(axis=1))
        results[name] = float(np.abs(edges[0] - edges[1]).mean())
    return results


def profile_review(root, views, data):
    model = geometry.parse_binary_model(data, readonly=True)
    points, faces, _, _, _ = materials.assemble(model)
    trial = eyes.ear.review.trial
    results = []
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        masks = archive[trial.MASK].astype(bool)
    for slot in (2, 6):
        origin, axes = eyes.ear.review.camera(slot, views)
        ids, _ = appearance.visible_triangle_samples(points @ axes.T + origin, faces)
        results.append(
            {
                "slot": slot,
                "maePx": profile_errors(
                    masks[slot], ids[: materials.SIZE] >= 0, axes[0, 2] > 0
                ),
            }
        )
    return results


ANGLE_REPORT = "skin-angles.json"


def paired_angles(points, edited, faces):
    """동일한 원본 모서리 집합에서 절개선을 제외한 입술 주변과 코의 면 사이 각도를 대조한다."""
    edges = np.sort(
        np.stack([faces, np.roll(faces, 1, axis=1)], -1).reshape(-1, 2), axis=1
    )
    order = np.lexsort(edges.T).reshape(-1, 2)
    shared = edges[order[:, 0]]
    if not np.array_equal(shared, edges[order[:, 1]]) or len(
        np.unique(shared, axis=0)
    ) != len(shared):
        raise ValueError("두 면이 공유하는 닫힌 모서리가 필요합니다.")
    x, y, z = (points[shared].mean(1) * 1000).T
    masks = {
        "lipSurround": (abs(x) > 5)
        & (abs(x) < 24)
        & (abs(y - 768.5) < 9)
        & (z > 74)
        & (abs(y - 769) > 1.8),
        "nose": (abs(x) < 18) & (y > 786) & (y < 797) & (z > 86),
    }
    philtrum = (abs(x) < 6) & (y > 776) & (y < 785) & (z > 86)
    if philtrum.any():
        masks["philtrum"] = philtrum
    result = {}
    for key, mesh in (("before", points), ("after", edited)):
        a, b, c = mesh[faces].transpose(1, 0, 2)
        n = np.cross(b - a, c - a)
        length = np.linalg.norm(n, axis=1)
        if np.any(length <= 0):
            raise ValueError("퇴화한 삼각형입니다.")
        n /= length[:, None]
        dot = (n[order[:, 0] // 3] * n[order[:, 1] // 3]).sum(1)
        angle = np.degrees(np.arccos(np.clip(dot, -1, 1)))
        result[key] = {
            name: {
                "edges": int(mask.sum()),
                "p95Deg": float(np.percentile(angle[mask], 95)),
                "peakDeg": float(angle[mask].max()),
            }
            for name, mask in masks.items()
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("before", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--camera-source", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(RELAX_OPTION, dest="relax", action="store_true")
    mode.add_argument(FAIR_OPTION, dest="fair", action="store_true")
    mode.add_argument(PROFILE_OPTION, dest="profile", action="store_true")
    mode.add_argument(REFINE_OPTION, action="store_true")
    args = parser.parse_args()
    blob = build(
        (args.before / eyes.ear.stage.MODEL).read_bytes(),
        args.refine,
        args.profile,
        args.fair,
        args.relax,
    )
    if args.camera_source:
        views = eyes.ear.inputs(args.before.parent, args.camera_source)[0]
        rows = tooth_exposure(blob, views)
        profiles = profile_review(args.before.parent, views, blob)
        if (args.refine or args.profile or args.fair or args.relax) and any(
            row["teethPx2"] for row in rows
        ):
            raise ValueError("중립 상태에서 치아가 노출됩니다.")
    if args.fair or args.relax:
        original = geometry.parse_binary_model(
            (args.before / eyes.ear.stage.MODEL).read_bytes(), readonly=True
        )
        p, f = surface.read_part(original, 0)[2:4]
        q = surface.read_part(geometry.parse_binary_model(blob, readonly=True), 0)[2]
        angles = paired_angles(p, q, f)
    args.out.mkdir()
    if args.fair or args.relax:
        (args.out / ANGLE_REPORT).write_text(json.dumps(angles, indent=2))
    if args.camera_source:
        (args.out / PROFILE_REPORT).write_text(json.dumps(profiles, indent=2))
        (args.out / TEETH_REPORT).write_text(json.dumps(rows, indent=2))
    (args.out / eyes.ear.stage.MODEL).write_bytes(blob)
