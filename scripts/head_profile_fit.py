"""v80 연결 두상에서 양측 외곽을 먼저 맞추고 정합된 볼·하악 깊이를 보정한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import (
    binary_fill_holes,
    distance_transform_edt,
    gaussian_filter,
    map_coordinates,
)

from scripts import head_expression_preview as expression
from scripts import head_helix_distort as warp
from scripts import head_mapped_ear as ear
from workflow.domains.modeling_studio import (
    display_glb,
    geometry,
    region_transfer,
    surface,
)

SIDES = (ear.review.SIDE, 6)
METRICS = "profile.json"
smooth = ear.fresh.head.smooth


def distance(mask):
    filled = binary_fill_holes(mask)
    if not filled.any() or filled.all():
        raise ValueError("측면 실루엣 경계가 없습니다.")
    return distance_transform_edt(filled) - distance_transform_edt(~filled)


def protected(points):
    # 입술·눈꺼풀의 접촉면은 원본 표정에서 검증한 좌표를 유지한다.
    x, y, z = points.T * 1000
    lock = (
        smooth((49 - abs(x)) / 12)
        * smooth((y - 735) / 13)
        * smooth((855 - y) / 14)
        * smooth((z - 5) / 22)
    )
    lock *= 1 - smooth((z - 76) / 9) * smooth((y - 780) / 10) * smooth((813 - y) / 12)
    return lock


def step(points, faces, views, masks):
    shifts = []
    x, y, z = points.T * 1000
    for slot in SIDES:
        _, visible = ear.render(points, faces, views, slot)
        src = distance(visible)
        diff = gaussian_filter(
            (distance(masks[slot]) - src) * np.exp(-0.5 * (src / 17) ** 2), 5
        )
        dy, dx = np.gradient(gaussian_filter(src, 5))
        origin, axes = ear.review.camera(slot, views)
        u, v, _ = (np.c_[x * 0, y, z] @ axes.T + origin).T

        def sample(field, v=v, u=u):
            return map_coordinates(field, [v, u], order=1)

        gain = -sample(diff)
        shifts.append(
            np.c_[
                0 * gain, gain * sample(dy) / axes[1, 1], gain * sample(dx) / axes[0, 2]
            ]
        )
    # 안와 내부와 구강 깊은 부분을 고정한다.
    weight = smooth((53 - abs(x)) / 38) * (
        1
        - smooth((y - 780) / 21)
        * smooth((854 - y) / 24)
        * smooth((80 - z) / 14)
        * smooth((z - 5) / 15)
    )
    weight *= 1 - smooth((y - 751) / 12) * smooth((788 - y) / 12) * smooth(
        (78 - z) / 7
    ) * smooth(z / 12)
    weight *= 1 - protected(points)
    return points + 0.00085 * weight[:, None] * np.mean(shifts, axis=0)


def scores(points, faces, views, masks):
    values = []
    for slot in (ear.review.FRONT, *SIDES):
        target = masks[slot]
        _, visible = ear.render(points, faces, views, slot)
        values.append(float((target & visible).sum() / (target | visible).sum()))
    return values


def rim(points, faces, aligned, ref, target, gain):
    """정면 투영을 보존하도록 측면 이륜의 수평 오차만 전후축에 적용한다."""
    slot = ear.review.SIDE
    depth, visible = ear.render(points, faces, aligned, slot)
    head = warp.head_map(target, binary_fill_holes(visible), facial=True)
    _, valid, coords, _ = warp.align(ref, target, depth, visible, facial=True)
    shift, _ = warp.project_residual(
        gaussian_filter(head[1] - coords[1], 4), valid, coords
    )
    origin, axes = ear.review.camera(slot, aligned)
    mirror = points.copy()
    mirror[:, 0] = -abs(mirror[:, 0])
    u, v, r = (mirror * 1000 @ axes.T + origin).T
    delta = map_coordinates(shift, [v, u], order=1) * smooth((r - 64) / 15)
    result = points.copy()
    result[:, 2] += gain * 0.001 * delta / axes[0, 2]
    return result


def relief(field):
    return field - np.max(field[:, 208:301], axis=1, keepdims=True)


def cheek(points, faces, aligned, ref, target):
    slot = ear.review.SIDE
    depth, visible = ear.render(points, faces, aligned, slot)
    registered, valid, coords, stats = warp.align(
        ref, target, depth, visible, facial=True
    )
    y, x = np.indices(ref.shape)
    zone = (
        smooth((x - 195) / 30)
        * smooth((319 - x) / 30)
        * smooth((y - 212) / 32)
        * smooth((326 - y) / 24)
    )
    a, b = np.gradient(coords[0])
    c, h = np.gradient(coords[1])
    jac = (a * h - b * c)[zone > 0]
    if (
        not np.isfinite(jac).all()
        or jac.min() <= 0
        or not (valid & target)[zone > 0].all()
        or stats["both"]["edgePeakInnerMaePx"][0] > warp.MAX_EDGE_MAE_PX
    ):
        raise ValueError("볼과 하악 정합을 먼저 확인하세요.")
    # 원화 상대 깊이를 단면별로 맞추고 미세한 추정 노이즈의 전사를 막는다.
    err = relief(ref) * 360 - relief(registered)
    if not np.isfinite(err[zone > 0]).all():
        raise ValueError("볼의 깊이가 누락됐습니다.")
    shift = gaussian_filter(zone * np.clip(np.nan_to_num(err), -5, 6), 12)
    field, _ = warp.project_residual(shift, valid, coords)
    origin, axes = ear.review.camera(slot, aligned)
    mirror = points.copy()
    mirror[:, 0] = -abs(mirror[:, 0])
    u, v, r = (mirror * 1000 @ axes.T + origin).T
    gain = map_coordinates(field, [v, u], order=1) * smooth((r - 21) / 15)
    result = points.copy()
    gain *= 1 - protected(points)
    result[:, 0] += np.sign(points[:, 0]) * 0.00042 * gain
    return result, stats


# r27.1 정면 높이에 정합한 측면에서 관자놀이를 기준으로 돌출량을 잰다.
ZONES = {"orbit": np.s_[168:205, 262:301], "zygoma": np.s_[210:248, 263:308]}
TEMPLE = slice(232, 246)
DEPTH_SCALE = 360
ORBIT_OPTION = "--orbital"
ARCH_OPTION = "--arch-mm"


def prominence(points, faces, aligned, ref, mask, eyes):
    slot = ear.review.SIDE
    depth, visible = ear.render(points, faces, aligned, slot)
    for vertices, triangles in eyes:
        globe, covered = ear.render(vertices, triangles, aligned, slot)
        depth = np.where(covered & (~visible | (globe > depth)), globe, depth)
        visible = visible | covered
    registered, valid, coords, stats = warp.align(
        ref, mask, depth, visible, facial=True
    )
    if stats["both"][warp.EDGE_MAE][0] > warp.MAX_EDGE_MAE_PX:
        raise ValueError("측면 이륜의 대응을 확인하세요.")

    def relative(field):
        return field - np.mean(field[:, TEMPLE], axis=1, keepdims=True)

    residual = relative(ref) * DEPTH_SCALE - relative(registered)
    errors = {}
    for name, region in ZONES.items():
        rows = region[0]
        if (
            not (valid & mask)[region].all()
            or not (valid & mask)[rows, TEMPLE].all()
            or not np.isfinite(residual[region]).all()
        ):
            raise ValueError("안와와 광대의 측면 깊이가 부족합니다.")
        errors[name] = float(np.abs(residual[region]).mean())
    return errors, residual, valid, coords, stats


FRONT_CHEEK = np.s_[211:248, 246:295]
FRONT_ANCHOR = slice(233, 241)


def front_residual(ref, depth, visible):
    """고정된 코 옆 기준점과 광대가 모두 보일 때만 전후 깊이 차이를 계산한다."""

    def relative(field):
        return field - field[:, FRONT_ANCHOR].mean(1, keepdims=True)

    valid = visible & np.isfinite(ref) & np.isfinite(depth)
    if not valid[FRONT_CHEEK].all() or not valid[FRONT_CHEEK[0], FRONT_ANCHOR].all():
        raise ValueError("정면 광대의 기준 깊이를 확인하세요.")
    return relative(ref) * DEPTH_SCALE - relative(depth)


def front_balance(points, faces, aligned, ref, eyes, gain):
    """측면 폭 조정으로 밀린 정면 광대 깊이를 코 옆 기준 단면에 맞춘다."""
    slot = ear.review.FRONT
    depth, visible = ear.render(points, faces, aligned, slot)

    residual = front_residual(ref, depth, visible)
    y, x = np.indices(ref.shape)
    zone = (
        smooth((y - 200) / 17)
        * smooth((265 - y) / 20)
        * smooth((x - 238) / 15)
        * smooth((306 - x) / 14)
    )
    field = gaussian_filter(zone * np.clip(np.nan_to_num(residual), -4, 4), 5)
    origin, axes = ear.review.camera(slot, aligned)
    mirror = points.copy()
    mirror[:, 0] = abs(mirror[:, 0])
    u, v, r = (mirror * 1000 @ axes.T + origin).T
    globe = eyes[0][0] * 1000
    center = (globe.min(0) + globe.max(0)) / 2
    radius = np.linalg.norm(globe - center, axis=1).max()
    clearance = np.linalg.norm(mirror * 1000 - center, axis=1) - radius
    weight = smooth((clearance - 4) / 10) * smooth((r - 35) / 15)
    q = points.copy()
    q[:, 2] += gain * 0.001 * weight * map_coordinates(field, [v, u], order=1)
    return q


def lid_protection(points):
    """r27.1의 눈 감기 변형 범위를 고정하고 눈꼬리 아래에서 변위를 서서히 복원한다."""
    x, y, z = points.T * 1000
    return (
        smooth((63 - abs(x)) / 8)
        * smooth((y - 809) / 11)
        * smooth((849 - y) / 11)
        * smooth((z - 42) / 12)
    )


def orbital_fit(points, faces, aligned, ref, mask, eyes, front):
    """구형 안구와 눈꺼풀 접촉면을 보호하고 안와 외측과 광대의 폭을 좌우 대칭으로 조절한다."""
    args = faces, aligned, ref, mask, eyes
    before, residual, valid, coords, _ = prominence(points, *args)
    y, x = np.indices(mask.shape)
    zone = (
        smooth((y - 145) / 32)
        * smooth((270 - y) / 35)
        * smooth((x - 243) / 30)
        * smooth((322 - x) / 27)
    )
    field = gaussian_filter(zone * np.clip(np.nan_to_num(residual), -5, 5), 7)
    shift, _ = warp.project_residual(field, valid, coords)
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    mirror = points.copy()
    mirror[:, 0] = -abs(mirror[:, 0])
    u, v, r = (mirror * 1000 @ axes.T + origin).T
    globe = eyes[1][0] * 1000
    center = (globe.min(0) + globe.max(0)) / 2
    radius = np.linalg.norm(globe - center, axis=1).max()
    clearance = np.linalg.norm(mirror * 1000 - center, axis=1) - radius
    weight = smooth((clearance - 4) / 11) * smooth((r - 31) / 18) * smooth((69 - r) / 9)
    q = points.copy()
    q[:, 0] += (
        np.sign(points[:, 0])
        * 0.00058
        * weight
        * map_coordinates(shift, [v, u], order=1)
    )
    q = q.astype("f").astype(float)
    q = front_balance(q, faces, aligned, front, eyes, 0.8).astype("f").astype(float)
    q = (q + (points - q) * lid_protection(points)[:, None]).astype("f").astype(float)
    after, _, _, _, stats = prominence(q, *args)
    if any(after[key] >= value for key, value in before.items()):
        raise ValueError("안와 또는 광대 돌출 오차가 개선되지 않았습니다.")

    def front_error(vertices):
        depth, visible = ear.render(vertices, faces, aligned, ear.review.FRONT)
        return float(np.abs(front_residual(front, depth, visible)[FRONT_CHEEK]).mean())

    original, corrected = front_error(points), front_error(q)
    if corrected > original:
        raise ValueError("정면 광대 깊이가 악화됐습니다.")
    stats["frontCheekMae"] = [original, corrected]
    stats["relativeMaeBefore"] = before
    stats["relativeMaeAfter"] = after
    return q, stats


def arch(points, strength):
    """r27.1 광대 바깥 면에 매끄러운 변위를 주고 눈꺼풀과 코, 귀 뿌리를 고정한다."""
    x, y, z = points.T * 1000
    radius = ((abs(x) - 55) / 14) ** 2 + ((y - 809) / 23) ** 2 + ((z - 54) / 19) ** 2
    gain = np.exp(-0.5 * radius) * smooth((y - 770) / 18) * smooth((846 - y) / 20)
    gain *= (
        smooth((abs(x) - 30) / 12) * smooth((z - 17) / 18) * smooth((73 - abs(x)) / 12)
    )
    distance = np.hypot(np.maximum(abs(x) - 55, 0) * 2, np.maximum(820 - y, 0))
    gain *= smooth(distance / 22)
    return (
        points
        + strength
        * 0.001
        * gain[:, None]
        * np.c_[np.sign(x) * 0.84, x * 0, np.ones_like(z) * 0.54]
    )


def run(root, source, candidate, out, orbital=False, arch_mm=None):
    views, archive, _ = ear.inputs(root, source)
    trial = ear.review.trial
    with np.load(root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE) as raw:
        masks = raw[trial.MASK].astype(bool)
    model = geometry.parse_binary_model((candidate / ear.stage.MODEL).read_bytes())
    part = surface.read_part(model, 0)
    points, faces = part[2:4]
    before = scores(points, faces, views, masks)
    q = points.copy()
    if arch_mm is not None:
        profile = before
        q = arch(points, arch_mm)
        stats = {"archMm": arch_mm}
    elif orbital:
        profile = before
        eyes = [surface.read_part(model, i)[2:4] for i in (1, 2)]
        slot = ear.review.SIDE
        with np.load(archive) as data:
            q, stats = orbital_fit(
                q,
                faces,
                ear.cut.aligned_views(views),
                data[f"{ear.DEPTH_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{slot}"],
                eyes,
                data[f"{ear.DEPTH_KEY}{ear.review.FRONT}"],
            )
    else:
        for _ in range(3):
            q = step(q, faces, views, masks)
        profile = scores(q, faces, views, masks)
        if min(np.subtract(profile, before)) < 0:
            raise ValueError("외곽 정합 후 정면 또는 측면이 악화됐습니다.")
        slot = ear.review.SIDE
        with np.load(archive) as data:
            q = rim(
                q,
                faces,
                ear.cut.aligned_views(views),
                data[f"{ear.DEPTH_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{slot}"],
                1,
            )
            q, stats = cheek(
                q,
                faces,
                ear.cut.aligned_views(views),
                data[f"{ear.DEPTH_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{slot}"],
            )
    q = q.astype("f").astype(float)
    region_transfer.verify(points, q, faces, [])
    after = scores(q, faces, views, masks)
    print(before, profile, after, flush=True)
    if after[0] < before[0] or np.any(np.subtract(after[1:], profile[1:]) < -0.0001):
        raise ValueError("볼 보정 후 실루엣을 확인하세요.")
    if ear.topology.self_intersections(q, faces)["count"]:
        raise ValueError("피부 자기 교차가 있습니다.")
    surface.write_part(model, part, q, faces)
    normals = surface.calculate_vertex_normals(q, faces)
    for target in part[1][display_glb.TARGETS]:
        delta = model.read_accessor_values(target[geometry.VERTEX_POSITION_FIELD])
        moved = surface.calculate_vertex_normals(q + delta, faces)
        target[geometry.VERTEX_NORMAL_FIELD] = model.append_accessor_values(
            moved - normals, geometry.GLB_VECTOR_FORMAT
        )
    report = {
        "before": before,
        "profile": profile,
        "after": after,
        "registration": stats,
    }
    print(report, flush=True)
    expression.review(model.serialize_binary_model(), views, out)
    (out / METRICS).write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("root", "source", "candidate", "out"):
        parser.add_argument(arg, type=Path)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument(ARCH_OPTION, type=float, choices=(2.0, 2.5, 3.0))
    modes.add_argument(ORBIT_OPTION, action="store_true")
    run(**vars(parser.parse_args()))
