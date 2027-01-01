"""r27.174의 이개강 안쪽을 대칭으로 메우는 검수 전용 실험. 등록본을 바꾸지 않는다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

from scripts import head_mapped_ear as ear
from scripts import head_rear_gradient

RADII_MM = (6, 8, 4)
CENTER_PX = (171, 214)


def guided_surface(unit, depth, reference, mask, gain):
    """전체 두상의 국소 굴곡 차이를 계산한 뒤 이개강 단면별 중심과 폭을 제한한다."""
    if not 0 < gain <= 2 or not mask[196:227, 158:181].all():
        raise ValueError("이개강 단면의 정합 범위와 강도를 확인하세요.")
    ref, actual = [ear.review.relief(field, mask) for field in (reference, depth)]
    scales = np.array([ref[mask].std(), actual[mask].std()])
    if not np.isfinite(scales).all() or scales.min() < 1e-10:
        raise ValueError("두상 깊이 분포가 부족합니다.")
    residual = ref * scales[1] / scales[0] - actual
    target = gaussian_filter(depth + gain * residual, 1.1)
    columns = np.arange(162, 177)
    weights = np.clip(residual[:, columns], 0, 3)
    mass = weights.sum(axis=1)
    center = (weights @ columns + 4 * 170) / (mass + 4)
    width = np.sqrt((weights * (columns - center[:, None]) ** 2).sum(1) / (mass + 1))
    y = 211 - 14 * unit[:, 1]
    taper = ear.fresh.head.smooth((y - 210) / 8)

    def sample(values):
        return np.interp(y, np.arange(len(values)), gaussian_filter1d(values, 2))

    x = 169 + 1.5 * taper + 0.35 * (sample(center) - 170)
    x += (np.clip(6 + sample(width), 8, 10) - 3 * taper) * unit[:, 2]
    z = map_coordinates(target, [y, x], order=1) - 4 * (1 + unit[:, 0])
    return np.column_stack((x, y, z))


def blend_cap(screen, unit, axes, height):
    """가변 곡면의 바깥쪽에만 타원체 높이를 부드럽게 반영한다."""
    x, y, z = screen.T
    radius_x = RADII_MM[2] * np.linalg.norm(axes[0])
    radius_y = RADII_MM[1] * np.linalg.norm(axes[1])
    radial = (
        1 - ((x - CENTER_PX[0]) / radius_x) ** 2 - ((y - CENTER_PX[1]) / radius_y) ** 2
    )
    cap = height - RADII_MM[0] * (1 - np.sqrt(np.maximum(0, radial)))
    delta = cap - z
    smooth = ear.fresh.head.smooth
    influence = smooth(radial / 0.25) * smooth(-unit[:, 0] / 0.4)
    # 두 면이 1 mm 이내로 접근하면 최대값의 꺾임을 이차식으로 잇는다.
    lift = np.maximum(0, delta) + 0.25 * np.maximum(0, 1 - abs(delta)) ** 2
    return np.column_stack((x, y, z + influence * lift))


def pocket_metrics(steps):
    """동일한 r27.174 단면 범위에서만 가림 경계의 크기와 수를 비교한다."""
    values = [
        abs(s["deltaMm"])
        for s in steps["visibilityJumps"]
        if 195 < s["row"] < 230 and 168 < s["x"] < 183
    ]
    return {
        "maxGapMm": max(values, default=0.0),
        "over3mm": sum(v > 3 for v in values),
        "count": len(values),
    }


def reshape_boundaries(shape, origin, axes):
    """r27.174에서 상단 홈에 볼륨을 더하고 아래 이주 쪽의 돌출만 깎는다."""
    import manifold3d as md

    def tool(screen, radii):
        center = np.linalg.solve(axes, np.asarray(screen) - origin)
        volume = md.Manifold.sphere(1, 32).scale(radii).translate(tuple(center))
        return volume + volume.mirror((1, 0, 0))

    upper = tool((165, 195, 73), (7, 8, 4))
    lower = tool((177, 226, 79.5), (6, 4, 3))
    return (shape + upper) - lower


def band_counts(steps):
    """기존 안쪽 통계와 구분해 전체 단면 폭에서 3 mm 초과 경계를 센다."""
    bands = {"upper": (190, 205), "middle": (205, 223), "lower": (223, 240)}
    return {
        name: sum(
            lo <= s["row"] < hi and abs(s["deltaMm"]) > 3
            for s in steps["visibilityJumps"]
        )
        for name, (lo, hi) in bands.items()
    }


def section_solid(depth, base, origin, axes, *, window=np.s_[174:252, 145:198]):
    """두 깊이 격자의 둘레를 닫고 r27.1 측면 투영을 역변환한다."""
    import manifold3d as md

    y, x = np.mgrid[window]
    if not np.all(depth[y, x] > base[y, x]):
        raise ValueError("곡면의 앞뒤가 뒤집혔습니다.")
    t = np.arange(x.size).reshape(x.shape)
    a = t[:-1, :-1].ravel()
    c = a + x.shape[1]
    tris = np.vstack(
        [np.column_stack((a, c, a + 1)), np.column_stack((a + 1, c, c + 1))]
    )
    ring = np.r_[t[:, 0], t[-1, 1:], t[-2::-1, -1], t[0, -2:0:-1]]
    j = np.roll(ring, -1)
    n = x.size
    faces = np.vstack(
        [
            tris,
            tris[:, ::-1] + n,
            np.column_stack((j, ring, ring + n)),
            np.column_stack((j, ring + n, j + n)),
        ]
    )
    pts = np.vstack(
        [
            np.column_stack((x.ravel(), y.ravel(), d[y, x].ravel()))
            for d in (depth, base)
        ]
    )
    return md.Manifold(
        md.Mesh64(
            np.ascontiguousarray((pts - origin) @ np.linalg.inv(axes).T),
            np.ascontiguousarray(faces, dtype=np.uint64),
        )
    )


def air_layers(hits):
    """두상 안에서 시작한 광선의 모든 빈 구간을 기록한다. 위치만으로 해부 구조를 확정하지 않는다."""
    if not np.isfinite(hits).all():
        raise ValueError("단면 교점이 유한하지 않습니다.")
    front = np.sort(hits[hits > 0])
    if len(front) % 2 != 1:
        raise ValueError("두상 내부에서 시작한 단면의 교점 수를 확인하세요.")
    return front[:-1].reshape(-1, 2).tolist()


def rear_clearance(part, aligned, *, layers=None):
    """첫 공기층 보호 조건은 유지하고 필요하면 바깥쪽 접힘까지 별도 기록한다."""
    points, faces = part
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    screen = (points * 1000 @ axes.T + origin)[:, [1, 0, 2]]
    low, high = screen[faces, 0].min(1), screen[faces, 0].max(1)
    samples = []
    for row in range(195, 236, 5):
        first, last = ear.section_segments(
            screen, faces[(low <= row) & (high > row)], row
        )
        for column in (145, 149, 153, 157, 161):
            crossing = (first[:, 1] <= column) != (last[:, 1] <= column)
            a = first[crossing]
            delta = last[crossing] - a
            hits = a[:, 2] + (column - a[:, 1]) * delta[:, 2] / delta[:, 1]
            intervals = air_layers(hits)
            if layers is not None:
                layers.append({"row": row, "column": column, "intervalsMm": intervals})
            gap = intervals[0][1] - intervals[0][0] if intervals else 0.0
            samples.append({"row": row, "column": column, "gapMm": gap})
    return samples


def protected_bounds(depth, residual, gain, protect_front=False, crest_fit=False):
    """r27.174의 단면에서 귀 뒤 공간이 끝나는 위치와 r27.1 대이륜 위치를 보간한다."""
    y, x = np.indices(depth.shape)
    boundary = np.interp(
        y, [174, 190, 205, 214, 225, 235, 251], [153, 153, 157, 161, 165, 166, 168]
    )
    crest = np.interp(
        y,
        [195, 205, 210, 215, 220, 225, 230, 235, 240],
        [172, 169, 162, 157, 155, 154, 155, 160, 166],
    )
    smooth = ear.fresh.head.smooth
    target = (
        gaussian_filter(depth, 4)
        + gain * gaussian_filter(residual, 2.4)
        + 2
        * np.exp(-(((x - crest) / 3.3) ** 2))
        * smooth((y - 193) / 10)
        * smooth((241 - y) / 12)
    )
    weight = smooth(
        (1 - ((x - 170) / 24) ** 2 - ((y - 212) / 37) ** 2) / 0.62
    ) * smooth((x - boundary) / 6)
    weight *= 1 - 0.95 * np.exp(-(((x - 178) / 8) ** 2) - ((y - 229) / 10) ** 2)
    target = depth * (1 - weight) + target * weight
    lower = target - 16 * (1 - weight) ** 6 - 0.17
    # 뒷공간에서는 채움 도구를 두개골 내부에 두고 귓바퀴까지 연장하지 않는다.
    boundary = np.maximum(
        boundary, np.interp(y, [191, 198, 211, 215], [153, 162, 162, 161])
    )
    lower = np.minimum(lower, 26 + 90 * smooth((x - boundary + 1) / 2))
    upper = target + 18 * (1 - weight) ** 6 + 0.19
    upper = np.maximum(upper, 110 - 80 * smooth((x - boundary + 1) / 2))
    if protect_front:
        # r27.174 정면에서 변위가 집중된 상하단과 이주 쪽을 연속적으로 제외한다.
        window = smooth((177 - x) / 5) * smooth((y - 199) / 6) * smooth((226 - y) / 6)
        lower = np.minimum(lower, 26 + 90 * window)
        upper = np.maximum(upper, 110 - 80 * window)
    if crest_fit:
        # r27.1 측면의 대이륜 상단을 따라 채움면과 절삭면을 함께 이동한다.
        lift = 1.5 * np.exp(
            -(((x - 169 + 0.6 * (y - 205)) / 3.6) ** 2) - ((y - 205) / 5) ** 2
        )
        return lower + lift, upper + lift
    return lower, upper


def continuous_bounds(
    depth,
    reference,
    mask,
    gain,
    protect_rear=False,
    protect_front=False,
    crest_fit=False,
):
    """전체 두상의 굴곡 편차를 적용하고 타원 경계에서 기존 깊이로 복귀한다."""
    if not 0 < gain <= 2 or not mask[174:252, 145:198].all():
        raise ValueError("측면 입력 범위와 강도를 확인하세요.")
    ref, actual = [ear.review.relief(field, mask) for field in (reference, depth)]
    scales = np.array([ref[mask].std(), actual[mask].std()])
    if not np.isfinite(scales).all() or scales.min() < 1e-10:
        raise ValueError("두상 깊이 분포가 부족합니다.")
    residual = ref * scales[1] / scales[0] - actual
    if protect_rear or protect_front:
        return protected_bounds(depth, residual, gain, protect_front, crest_fit)
    y, x = np.indices(depth.shape)
    target = gaussian_filter(depth, 4) + gain * gaussian_filter(residual, 3)
    target = np.minimum(target, depth.max(1)[:, None] - 0.6)
    weight = ear.fresh.head.smooth(
        (1 - ((x - 170) / 24) ** 2 - ((y - 212) / 37) ** 2) / 0.62
    )
    target = depth * (1 - weight) + target * weight
    margin = (1 - weight) ** 6
    return target - 16 * margin - 0.063, target + 18 * margin + 0.083


def continuous_shell(shape, origin, axes, guide):
    lower, upper = continuous_bounds(*guide)
    fill = section_solid(lower, np.full_like(lower, 25), origin, axes)
    clip = section_solid(np.full_like(upper, 130), upper, origin, axes)
    return (shape + fill + fill.mirror((1, 0, 0))) - clip - clip.mirror((1, 0, 0))


def fill_pocket(
    points,
    faces,
    aligned,
    height,
    guide=None,
    blend=False,
    boundaries=False,
    continuous=False,
):
    """원래 피부와 두 타원체의 합집합으로 겹친 내부 면을 제거한다."""
    import manifold3d as md

    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    center = np.linalg.solve(
        axes, np.array([*CENTER_PX, height - RADII_MM[0]]) - origin
    )
    mesh = md.Mesh64(
        np.ascontiguousarray(points * 1000, dtype=np.float64),
        np.ascontiguousarray(faces, dtype=np.uint64),
    )
    shape = md.Manifold(mesh)
    if continuous:
        combined = continuous_shell(shape, origin, axes, guide)
    else:
        if guide is None:
            fill = md.Manifold.sphere(1, 32).scale(RADII_MM).translate(tuple(center))
        else:
            sphere = md.Manifold.sphere(1, 48).to_mesh64()
            unit = np.asarray(sphere.vert_properties[:, :3])
            screen = guided_surface(unit, *guide)
            if blend:
                screen = blend_cap(screen, unit, axes, height)
            positions = (screen - origin) @ np.linalg.inv(axes).T
            fill = md.Manifold(
                md.Mesh64(
                    np.ascontiguousarray(positions),
                    np.ascontiguousarray(sphere.tri_verts, dtype=np.uint64),
                )
            )
        combined = shape + fill + fill.mirror((1, 0, 0))
        if boundaries:
            combined = reshape_boundaries(combined, origin, axes)
    if combined.status() != md.Error.NoError or combined.is_empty():
        raise ValueError("이개강 곡면 결합에 실패했습니다.")
    output = combined.to_mesh64()
    return np.array(output.vert_properties[:, :3]) * 0.001, np.array(
        output.tri_verts, dtype=int
    )


def rim_profile(row):
    """r27.1 측면에서 가림 경계 후보와 가장 높은 부분의 폭을 따로 측정한다."""
    if len(row) < 5 or not np.isfinite(row).all() or np.ptp(row) <= 0:
        return None
    edge = int(np.argmax(np.diff(row)))
    peak = int(np.argmax(row))
    if not 0 < edge < peak < len(row) - 1:
        return None
    threshold = row[peak] - 0.05 * np.ptp(row)
    lower = np.flatnonzero(row[:peak] < threshold)
    upper = np.flatnonzero(row[peak:] < threshold)
    width = int(peak + upper[0] - lower[-1] - 1) if lower.size and upper.size else None
    return {"edgePx": edge + 0.5, "peakPx": peak, "topWidthPx": width}


def rim_sections(fields, common):
    """전체 두상 깊이의 같은 측면 열을 사용한다. 창 경계에서 잘린 폭은 미측정이다."""
    left, right = 112, 162
    records = []
    for y in range(195, 231):
        if not common[y, left:right].all():
            records.append({"row": y, "profiles": None})
            continue
        profiles = [rim_profile(field[y, left:right]) for field in fields]
        for profile in profiles:
            if profile is not None:
                profile["edgePx"] += left
                profile["peakPx"] += left
        records.append({"row": y, "profiles": profiles})
    return records


def relax_folds(
    points, faces, aligned, iterations, lock_clearance=False, crest_fit=False
):
    """r27.174의 접힘 주변에서만 좌우 이웃 평균을 매 단계 대칭으로 맞춘다."""
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    smooth = ear.fresh.head.smooth
    # 대이륜만 조정할 때 이주와 귓불을 평활화 범위에서 제외한다.
    right, top, bottom, fade = (178, 195, 231, 10) if crest_fit else (190, 172, 254, 13)
    weight = (
        smooth((x - 148) / 10)
        * smooth((right - x) / 10)
        * smooth((y - top) / fade)
        * smooth((bottom - y) / 15)
        * smooth((z - 67) / 8)
        * smooth((93 - z) / 6)
    )
    if lock_clearance:
        # r27.174에서 귀 뒤 공기층과 맞닿는 삼각형을 지나서부터 이동한다.
        weight *= smooth((x - 168) / 5)
    active = np.flatnonzero(weight)
    reflection = ear.surface.REFLECTION
    distance, partner = cKDTree(points).query(points * reflection)
    if (
        not active.size
        or distance.max() > 1e-7
        or np.any(partner[partner] != np.arange(len(points)))
    ):
        raise ValueError("대칭 정점과 편집 범위를 확인하세요.")
    u, v = faces.ravel(), np.roll(faces, 1, axis=1).ravel()
    neighbors = csr_matrix((np.ones(len(u)), (u, v)), shape=(len(points), len(points)))[
        active
    ]
    degree = np.asarray(neighbors.sum(axis=1))
    result = points.copy()
    for _ in range(iterations):
        mean = (neighbors @ result) / degree
        result[active] += 0.45 * weight[active, None] * (mean - result[active])
        result[active] = (result[active] + result[partner[active]] * reflection) / 2
    return result, faces


def rim_curve(fields, common):
    """r27.1 상하단까지 포함해 가림 경계 후보의 위치와 1행 간격 기울기를 비교한다."""
    left = 112
    window = np.s_[176:251, left:171]
    if not common[window].all():
        raise ValueError("이륜 경계 측정 범위의 가시성을 확인하세요.")
    traces = []
    for field in fields:
        rise = np.diff(field[window], axis=1)
        if not np.isfinite(rise).all() or np.any(rise.max(axis=1) <= 0):
            raise ValueError("이륜 외곽의 깊이 증가 지점을 확인하세요.")
        traces.append(rise.argmax(axis=1) + left + 0.5)
    errors = np.asarray(traces[1:]) - traces[0]
    return {
        "startRow": window[0].start,
        "edgePx": np.asarray(traces).tolist(),
        "meanErrorPx": np.abs(errors).mean(axis=1).tolist(),
        "meanSlopeError": np.abs(np.diff(errors, axis=1)).mean(axis=1).tolist(),
    }


def shape_rim(points, aligned, extend_rim=False):
    """r27.174 측면의 외측 경계와 최고점을 따로 옮기고 대이륜 쪽으로 감쇠한다."""
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    smooth = ear.fresh.head.smooth
    peak = np.interp(
        y,
        np.arange(190, 241, 5),
        [144, 144, 144, 146, 146, 144, 144, 146, 146, 148, 150],
    )
    outer = smooth((y - 188) / 8) * smooth((z - 85) / 5)
    shift = (
        (7 + 2 * smooth((x - 137) / 10))
        * outer
        * smooth((249 - y) / 19)
        * smooth((155 - x) / 9)
    )
    if extend_rim:
        # 윗부분과 귓불은 중앙보다 외측 깊이가 작다. 귀 뒤 공기층을 건드리지 않도록 중앙 한계는 유지한다.
        depth_limit = 85 - 5 * (1 - smooth((y - 186) / 8)) - 7 * smooth((y - 236) / 13)
        inner_limit = 155 + 12 * smooth((y - 236) / 15)
        shift = (
            (7 + 2 * smooth((x - 137) / 10))
            * smooth((y - 168) / 20)
            * smooth((z - depth_limit) / 5)
            * smooth((275 - y) / 30)
            * smooth((inner_limit - x) / 9)
        )
    groove = (
        3
        * outer
        * smooth((x - peak - 1) / 5)
        * smooth((158 - x) / 6)
        * smooth((244 - y) / 14)
    )
    crest = (
        0.7
        * np.exp(-(((x - 169) / 3) ** 2) - ((y - 205) / 4) ** 2)
        * smooth((z - 76) / 6)
        * smooth((x - 164) / 3)
    )
    # 귓바퀴 아래쪽에서 정면 투영 폭이 줄어드는 것을 보상한다.
    support = (
        0.02
        * np.exp(-(((y - 223) / 4) ** 2))
        * smooth((z - 89) / 2)
        * smooth((154 - x) / 5)
    )
    result = points.copy()
    result[:, 2] -= shift / (1000 * axes[0, 2])
    result[:, 0] += np.sign(points[:, 0]) * (crest + support - groove) * 0.001
    return result


def rear_directions(fields, common):
    """후면 전체에서 마스크 경계를 보정하고 r27.1 귀 바깥의 경사 방향을 비교한다."""
    y, x = np.indices(common.shape)
    zone = (
        ear.binary_erosion(common, iterations=3)
        & (y >= 176)
        & (y <= 250)
        & (x > 60)
        & (x < 80)
    )
    support = gaussian_filter(common.astype(float), 1.5)
    directions = []
    for field in fields:
        if not np.isfinite(field[common]).all():
            raise ValueError("후면 깊이에 유효하지 않은 값이 있습니다.")
        smooth = gaussian_filter(np.where(common, field, 0.0), 1.5) / np.maximum(
            support, 1e-9
        )
        gradient = np.stack(np.gradient(smooth), axis=-1)
        length = np.linalg.norm(gradient, axis=-1)
        zone &= length > 1e-12
        directions.append(gradient / np.maximum(length[:, :, None], 1e-12))
    if not zone.any():
        raise ValueError("후면 경사를 비교할 표본이 없습니다.")
    return {
        "samples": int(zone.sum()),
        "cosine": [
            float((directions[0][zone] * value[zone]).sum(axis=1).mean())
            for value in directions[1:]
        ],
    }


def blend_rear_rim(original, shaped, aligned):
    """측면에서 이동한 이륜과 귀 뒤쪽의 경계에만 변위를 이어 준다."""
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    mirror = original.copy()
    mirror[:, 0] = -abs(original[:, 0])
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((141 - x) / 4)
        * smooth((y - 183) / 15)
        * smooth((240 - y) / 15)
        * smooth((z - 81) / 4)
        * (1 - smooth((z - 85) / 5))
    )
    result = shaped.copy()
    result[:, 2] -= weight * 7 / (1000 * axes[0, 2])
    return result


def rim_ripple(depth):
    """측면 고정 창의 행 방향 깊이 이차 차분 절댓값 평균을 기록한다."""
    band = depth[192:230, 140:154]
    if band.shape != (38, 14) or not np.isfinite(band).all():
        raise ValueError("이륜 깊이 표본을 확인하세요.")
    return float(np.abs(np.diff(band, 2, axis=0)).mean())


def rounded_rim_profile(depth, x, y):
    """r27.1의 측면 능선 근사곡선과 편집 전 두상 폭으로 둥근 단면을 정한다."""
    heights = gaussian_filter1d(depth[:, 130:156].max(axis=1), 1.5)
    height = np.interp(y, np.arange(len(heights)), heights)
    center = 134.4 + 0.005 * (y - 209) ** 2
    offset = x - center
    target = height - 2.8 * (1 - np.exp(-((offset / 3.25) ** 2)))
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((offset - 1) / 3)
        * smooth((158 - x) / 6)
        * smooth((y - 181) / 12)
        * smooth((236 - y) / 10)
    )
    return target, weight


def smooth_rim_depth(original, points, faces, aligned, round_rim=False):
    """전체 두상 측면의 가시 깊이를 이용해 변형 전 외측 피부의 가로 주름을 완화한다."""
    depth, mask = ear.render(points, faces, aligned, ear.review.SIDE)
    if not mask[172:250, 134:165].all():
        raise ValueError("이륜 주변의 깊이가 비어 있습니다.")
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)

    def project(vertices):
        mirrored = vertices.copy()
        mirrored[:, 0] = -abs(vertices[:, 0])
        return (mirrored * 1000 @ axes.T + origin).T

    x, y, z = project(points)
    original_depth = project(original)[2]
    target = map_coordinates(gaussian_filter(depth, (4, 1.2)), [y, x], order=1)
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((x - 140) / 4)
        * smooth((158 - x) / 6)
        * smooth((y - 188) / 9)
        * smooth((233 - y) / 11)
        * smooth((original_depth - 85) / 5)
    )
    limit = 2
    if round_rim:
        baseline, visible = ear.render(original, faces, aligned, ear.review.SIDE)
        if not visible[172:250, 130:156].all():
            raise ValueError("이륜 폭을 측정할 단면이 비어 있습니다.")
        target, weight = rounded_rim_profile(baseline, x, y)
        weight *= smooth((original_depth - 85) / 5)
        limit = 4
    result = points.copy()
    result[:, 0] += (
        np.sign(points[:, 0]) * 0.001 * weight * np.clip(target - z, -limit, limit)
    )
    return result


def lobule_edges(depth):
    """r27.1 귓불 경계의 가장 큰 깊이 증가 지점을 찾고 창 끝에 걸리면 중단한다."""
    band = depth[224:269, 112:190]
    if band.shape != (45, 78) or not np.isfinite(band).all():
        raise ValueError("귓불 측면 단면이 부족합니다.")
    rise = np.diff(band, axis=1)
    edge = rise.argmax(axis=1)
    if np.any((edge == 0) | (edge == rise.shape[1] - 1) | (rise.max(axis=1) <= 0)):
        raise ValueError("귓불 경계를 측정할 수 없습니다.")
    return 112.5 + edge


def align_lobule(points, faces, aligned, reference):
    """이륜 아래쪽의 편차를 부드럽게 연결하고 귀 뒤 공간과 아래 끝에서는 이동을 줄인다."""
    depth, visible = ear.render(points, faces, aligned, ear.review.SIDE)
    if not visible[224:269, 112:190].all():
        raise ValueError("귓불 주변에 가려진 단면이 있습니다.")
    edge = lobule_edges(depth)
    residual = gaussian_filter1d(edge - lobule_edges(reference), 1.7)
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    smooth = ear.fresh.head.smooth
    rows = np.arange(224, 269)
    limit = np.minimum(np.interp(y, rows, edge) + 16, 143 + 52 * smooth((y - 235) / 17))
    weight = (
        smooth((y - 226) / 10)
        * smooth((257 - y) / 8)
        * smooth((z - 68) / 12)
        * smooth((limit - x) / 5)
    )
    result = points.copy()
    result[:, 2] -= 0.65 * weight * np.interp(y, rows, residual) / (1000 * axes[0, 2])
    return result


def check_rebuilt(before, after):
    """닫힌 피부의 연결, 위상, 좌우 대칭 및 저장 후 퇴화면을 검사한다."""
    p, f = before
    q, g = after
    ear.check_shell(q, g)
    if 2 * len(p) - len(f) != 2 * len(q) - len(g):
        raise ValueError("결합으로 피부의 위상이 바뀌었습니다.")
    a, b, c = q[g].transpose(1, 0, 2)
    area = np.linalg.norm(np.cross(b - a, c - a), axis=1) * 5e5
    if not np.isfinite(area).all() or area.min() <= 0:
        raise ValueError("저장 후 퇴화면이 생겼습니다.")
    symmetry = float(cKDTree(q).query(q * ear.surface.REFLECTION)[0].max() * 1000)
    intersections = ear.topology.self_intersections(q, g)["count"]
    if symmetry > 1e-4 or intersections:
        raise ValueError(f"대칭 오차 {symmetry} mm, 자기 교차 {intersections}건")
    return {
        "symmetryMm": symmetry,
        "selfIntersections": intersections,
        "minAreaMm2": float(area.min()),
        "vertexDelta": len(q) - len(p),
    }


def run(
    root,
    source,
    out,
    height=None,
    guided_gain=None,
    blend=False,
    boundaries=False,
    continuous=False,
    protect_rear=False,
    protect_front=False,
    relax=0,
    lock_clearance=False,
    crest_fit=False,
    rim_fit=False,
    extend_rim=False,
    smooth_rim=False,
    round_rim=False,
    rear_blend=False,
    rear_fit=False,
    lobule_fit=False,
):
    if lobule_fit and not rear_fit:
        raise ValueError("귓불 정합에는 후면 최적화가 필요합니다.")
    if rear_fit and not rear_blend:
        raise ValueError("후면 최적화에는 경사 보정이 필요합니다.")
    if rear_blend and not round_rim:
        raise ValueError("후면 경사 보정에는 둥근 이륜 단면이 필요합니다.")
    if round_rim and smooth_rim:
        raise ValueError("단면 재조형과 깊이 평활화 중 하나만 선택하세요.")
    if (smooth_rim or round_rim) and not extend_rim:
        raise ValueError("이륜 깊이 평활화에는 상하단 연장이 필요합니다.")
    if extend_rim and not rim_fit:
        raise ValueError("상하단 연장에는 이륜 보정이 필요합니다.")
    if rim_fit and not crest_fit:
        raise ValueError("외측 이륜 실험에는 대이륜 보정이 필요합니다.")
    if crest_fit and not lock_clearance:
        raise ValueError("대이륜 보정에는 귀 뒤 간격 고정이 필요합니다.")
    if lock_clearance and not relax:
        raise ValueError("귀 뒤 간격 고정에는 평활화 횟수가 필요합니다.")
    if not 0 <= relax <= 20 or (relax and not protect_front):
        raise ValueError("정면 보호 실험에서만 0~20회 평활화할 수 있습니다.")
    protect_rear = protect_rear or protect_front
    if protect_rear:
        continuous = True
    if continuous and (blend or guided_gain is None):
        raise ValueError("연속 곡면에는 원화 강도만 지정하세요.")
    if boundaries and not blend:
        raise ValueError("상하단 실험에는 중앙 곡면 결합이 필요합니다.")
    if height is not None and guided_gain is not None and not blend:
        raise ValueError("높이와 원화 강도를 함께 지정하려면 곡면 결합을 선택하세요.")
    if height is None:
        height = 79
    if blend and guided_gain is None:
        raise ValueError("곡면 결합에는 원화 굴곡 강도가 필요합니다.")
    if not 75 <= height <= 80:
        raise ValueError("실험 범위는 75~80 mm입니다.")
    views, archive, _ = ear.inputs(root, source)
    aligned = ear.cut.aligned_views(views)
    model = ear.geometry.parse_binary_model(
        (source / ear.stage.MODEL).read_bytes(), readonly=True
    )
    parts = [ear.surface.read_part(model, i)[2:4] for i in range(3)]
    guide = None
    if guided_gain is not None:
        side = ear.review.SIDE
        depth, visible = ear.render(*parts[0], aligned, side)
        with np.load(archive) as data:
            guide = (
                depth,
                data[f"{ear.DEPTH_KEY}{side}"],
                visible & data[f"{ear.cut.MASK_KEY}{side}"],
                guided_gain,
            )
    if protect_rear:
        guide = (*guide, True, protect_front, crest_fit)
    rebuilt = fill_pocket(
        *parts[0], aligned, height, guide, blend, boundaries, continuous
    )
    if relax:
        rebuilt = relax_folds(*rebuilt, aligned, relax, lock_clearance, crest_fit)
    if rim_fit:
        original, faces = rebuilt
        shaped = shape_rim(original, aligned, extend_rim)
        if smooth_rim or round_rim:
            shaped = smooth_rim_depth(original, shaped, faces, aligned, round_rim)
        if rear_blend:
            shaped = blend_rear_rim(original, shaped, aligned)
        if rear_fit:
            shaped = head_rear_gradient.fit(original, shaped, faces, aligned, archive)
        if lobule_fit:
            shaped = align_lobule(shaped, faces, aligned, guide[1])
        rebuilt = shaped, faces
    blob = ear.fresh.serialize([rebuilt, *parts[1:]])
    saved = ear.geometry.parse_binary_model(blob, readonly=True)
    result = [ear.surface.read_part(saved, i)[2:4] for i in range(3)]
    stats = check_rebuilt(parts[0], result[0])
    pair = (parts[0], result[0])
    scores = {}
    with np.load(archive) as data:
        for slot in ear.SLOTS:
            (before, m), (after, n) = [
                ear.render(*part, aligned, slot) for part in pair
            ]
            if np.any(m != n):
                raise ValueError("실루엣이 달라졌습니다.")
            common = m & data[f"{ear.cut.MASK_KEY}{slot}"]
            ref = data[f"{ear.DEPTH_KEY}{slot}"]
            scores[slot] = [ear.compare(ref, d, common) for d in (before, after)]
            if slot == ear.review.REAR:
                stats.update(
                    rearDirections=rear_directions((ref, before, after), common)
                )
            if slot == ear.review.FRONT:
                delta = np.abs(after[m] - before[m])
                stats.update(
                    frontChangeMaxMm=float(delta.max()),
                    frontChangedOverMicron=int(np.count_nonzero(delta > 0.001)),
                )
            if slot == ear.review.SIDE:
                fields = (ref, before, after)
                stats.update(
                    zones=ear.side_errors(fields, common),
                    ridges=ear.ridge_errors(fields, common),
                    rimRippleMmPerPx2=[rim_ripple(d) for d in (before, after)],
                    rimCurve=rim_curve(fields, common),
                    rimSections=rim_sections(fields, common),
                )
                chart = ear.chart(fields, common)
    stats.update(
        source=source.name,
        heightMm=height if guide is None or blend else None,
        blend=blend,
        boundaries=boundaries,
        continuous=continuous,
        protectRear=protect_rear,
        protectFront=protect_front,
        relax=relax,
        lockClearance=lock_clearance,
        crestFit=crest_fit,
        rimFit=rim_fit,
        extendRim=extend_rim,
        smoothRim=smooth_rim,
        roundRim=round_rim,
        rearBlend=rear_blend,
        rearFit=rear_fit,
        lobuleFit=lobule_fit,
        guidedGain=guided_gain,
        headContours=scores,
        conchaSteps=[ear.concha_steps(part, aligned) for part in pair],
    )
    stats.update(
        pocketMetrics=[pocket_metrics(steps) for steps in stats["conchaSteps"]]
    )
    stats.update(bandCounts=[band_counts(steps) for steps in stats["conchaSteps"]])
    if continuous:
        layers = [[], []]
        stats.update(
            rearClearance=[
                rear_clearance(part, aligned, layers=trace)
                for part, trace in zip(pair, layers, strict=True)
            ],
            airLayers=layers,
        )
    if lock_clearance and stats["rearClearance"][0] != stats["rearClearance"][1]:
        raise ValueError("귀 뒤 간격이 달라져 실험본을 저장하지 않습니다.")
    out.mkdir(exist_ok=False)
    (out / ear.stage.MODEL).write_bytes(blob)
    chart.save(out / ear.DETAIL)
    ear.concha_chart(pair, aligned).save(out / ear.SECTION_CHART)
    stats.update(ear.fresh.draw(root, result, views, out))
    (out / ear.stage.METRICS).write_text(json.dumps(stats, indent=2, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument(
        "--protect-front",
        action="store_true",
        help="후면 보호와 함께 정면 변위를 줄이는 r27.174 실험",
    )
    parser.add_argument("--lobule-fit", action="store_true")
    parser.add_argument("--rear-fit", action="store_true")
    parser.add_argument("--rear-blend", action="store_true")
    parser.add_argument("--round-rim", action="store_true")
    parser.add_argument("--smooth-rim", action="store_true")
    parser.add_argument("--extend-rim", action="store_true")
    parser.add_argument("--rim-fit", action="store_true")
    parser.add_argument("--crest-fit", action="store_true")
    parser.add_argument("--lock-clearance", action="store_true")
    parser.add_argument("--relax", type=int, default=0)
    parser.add_argument("--protect-rear", action="store_true")
    parser.add_argument("--continuous", action="store_true")
    parser.add_argument("--boundaries", action="store_true")
    parser.add_argument("--blend", action="store_true")
    parser.add_argument("--height", type=float)
    parser.add_argument("--guided-gain", type=float)
    run(**vars(parser.parse_args()))
