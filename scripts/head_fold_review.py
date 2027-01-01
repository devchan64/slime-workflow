"""r27.174 기반 이개강 재구성 실험. 간격 변화가 있는 후보는 진단 전용으로 남긴다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

from scripts import head_concha_fill as fill
from scripts import head_mapped_ear as ear
from scripts import head_rim_sweep as rim

WINDOW = np.s_[181:249, 150:196]


def sculpt_surface(depth):
    """r27.1 측면 원화에서 읽은 곡선으로 연결 피부의 이륜 안쪽과 이개강을 재구성한다."""
    from scipy.interpolate import CubicSpline
    from scipy.spatial import cKDTree

    y, x = np.indices(depth.shape)

    def ridge(points, width):
        knots = np.arange(len(points))
        curve = CubicSpline(knots, points)(np.linspace(0, knots[-1], 400))
        distance = cKDTree(curve).query(np.stack([x, y], axis=-1))[0]
        return np.exp(-0.5 * (distance / width) ** 2)

    groove = ridge(
        [
            (176, 195),
            (169, 187),
            (157, 185),
            (150, 197),
            (151, 215),
            (157, 232),
            (167, 241),
        ],
        3.2,
    )
    arch = ridge([(160, 229), (156, 218), (160, 207), (171, 201), (176, 196)], 4.3)
    bowl = ridge([(174, 210), (167, 217), (166, 224), (173, 229), (179, 234)], 5.3)
    tragus = ridge([(182, 213), (179, 218), (181, 225)], 3.4)
    base = gaussian_filter(depth, 5.5)
    return base - 3.1 * groove + 2.6 * arch - 4.2 * bowl + 1.9 * tragus


def envelope(depth, taper=False, sculpt=False):
    """겹친 피부가 중앙에 남지 않도록 채움 높이를 절삭 한계보다 높게 둔다."""
    if depth.shape != (414, 414) or not np.isfinite(depth).all():
        raise ValueError("두상 측면 깊이를 확인하세요.")
    y, x = np.indices(depth.shape)
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((x - 149) / 6)
        * smooth((238 - y) / 9 + (x - 165) / 10 * smooth((x - 165) / 10))
        * smooth((194 - x) / 7)
        * smooth((y - 177) / 8)
        * smooth((249 - y) / 8)
    )
    target = depth + weight * (gaussian_filter(depth, 1.25) - depth)
    floor = np.minimum(depth - 3, 78 - 16 * smooth((x - 165) / 7))
    floor = np.maximum(floor, 76 * smooth((168 - x) / 5))
    floor = (depth - 2) * (1 - weight) + floor * weight
    floor -= 12 * smooth((x - 158) / 5) * smooth((202 - y) / 6) * smooth((y - 181) / 5)
    if taper:
        # 중앙에서만 채움면과 절삭면을 교차시키고 바깥쪽에서는 원래 피부로 복귀한다.
        target = depth + smooth((weight - 0.2) / 0.8) * (
            gaussian_filter(depth, 1.25) - depth
        )
        if sculpt:
            blend = (
                smooth((x - 153) / 6)
                * smooth((191 - x) / 6)
                * smooth((y - 184) / 6)
                * smooth((236 - y) / 7 + (x - 166) / 12 * smooth((x - 166) / 12))
            )
            target += blend * (sculpt_surface(depth) - target)
        top = (
            target
            + 0.5 * smooth((weight - 0.72) / 0.28)
            - 1.5 * (1 - smooth(weight / 0.75))
        )
        ceiling = target + 3 * (1 - smooth(weight / 0.76)) + 0.003
        return floor, np.maximum(top, floor + 0.1), ceiling
    top = np.maximum(target + 0.55 - 2.05 * (1 - weight), floor + 0.1)
    ceiling = target - 0.08 + 3 * (1 - weight)
    return floor, top, ceiling


def seam_roughness(depth):
    """직선 자국이 있던 두 구간에서 가로 깊이 이차 차분의 평균 절댓값을 구한다."""
    return [
        float(np.abs(np.diff(depth[191:228, x : x + 8], 2, axis=1)).mean())
        for x in (149, 186)
    ]


GUIDED_WINDOW = np.s_[181:249, 165:196]


def guided_shift(depth, residual, mask, *, regional=False):
    """두상 전체에서 환산한 굴곡 편차를 앞쪽 접힘 너머의 이개강에만 적용한다."""
    if not mask[GUIDED_WINDOW].all():
        raise ValueError("측면 공통 영역이 부족합니다.")
    if residual.shape != depth.shape or not np.isfinite(residual).all():
        raise ValueError("정합된 깊이 잔차를 확인하세요.")
    y, x = np.indices(depth.shape)
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((x - 165) / 6)
        * smooth((194 - x) / 7)
        * smooth((y - 181) / 7)
        * smooth((242 - y) / 8)
    )
    target = depth + weight * (
        gaussian_filter(depth, 1.25)
        - depth
        + np.clip(gaussian_filter(residual, 1.6), -3, 3)
    )
    shift = 0.35 * gaussian_filter(target - depth, 2.0) * weight
    if regional:
        # 이주와 귓불의 중심을 따로 두고 주변부의 완만한 깊이 변화는 유지한다.
        if not mask[210:263, 165:196].all():
            raise ValueError("이주와 귓불의 공통 영역이 부족합니다.")
        detail = gaussian_filter(residual, 1.5) - gaussian_filter(residual, 5)
        tragus = smooth(1 - ((x - 184) / 10) ** 2 - ((y - 225) / 16) ** 2)
        lobule = smooth(1 - ((x - 180) / 14) ** 2 - ((y - 252) / 10) ** 2)
        shift += (0.38 * tragus + 0.25 * lobule) * np.clip(detail, -1, 1)
    return shift


def fixed_contours(reference, before, after, common):
    """기준 메시의 백분위를 재사용해 국소 편집과 전역 재정규화의 영향을 구별한다."""
    inner = ear.binary_erosion(common, iterations=2)
    bounds = np.percentile(before[inner], [5, 95])
    target = ear.levels.levels(reference, inner)[1]
    original = ear.levels.levels(before, inner, bounds=bounds)[1]
    fixed = ear.levels.levels(after, inner, bounds=bounds)[1]
    adaptive = ear.levels.levels(after, inner)[1]
    return {
        "boundsMm": bounds.tolist(),
        "afterBoundsMm": np.percentile(after[inner], [5, 95]).tolist(),
        "distancePx": [ear.refine.score(target, t) for t in (original, fixed)],
        "fixedChanges": int(np.count_nonzero(np.logical_xor(original, fixed))),
        "adaptiveChanges": int(np.count_nonzero(np.logical_xor(original, adaptive))),
    }


PROFILE_STRIP = np.s_[175:199, 152:159]


def profile_target(depth, reference, common):
    """전체 두상 깊이의 상대 굴곡을 메시 단위로 환산한다."""
    if not common[PROFILE_STRIP].all():
        raise ValueError("이륜 상부 단면이 가려졌습니다.")
    ref, actual = [ear.review.relief(field, common) for field in (reference, depth)]
    scales = np.array([ref[common].std(), actual[common].std()])
    if not np.isfinite(scales).all() or scales.min() < 1e-10:
        raise ValueError("두상 깊이 분포가 부족합니다.")
    return depth + ref * scales[1] / scales[0] - actual


def fit_profile(depth, target):
    """양끝 두 행을 고정하고 높이 오차와 압축률의 이차 차분을 함께 최소화한다."""
    from scipy.optimize import lsq_linear

    rows, columns = (
        np.arange(section.start, section.stop) for section in PROFILE_STRIP
    )
    strip = depth[PROFILE_STRIP]
    weight = ear.fresh.head.smooth((columns - 148) / 10)
    amp = np.mean(np.maximum(strip - 83, 0) * weight, axis=1)
    diff = (strip - target[PROFILE_STRIP]).mean(1)
    basis = np.eye(len(rows))[:, 2:-2]
    design = np.vstack([amp[:, None] * basis, 6 * np.diff(basis, 2, axis=0)])
    solution = lsq_linear(design, np.r_[diff, np.zeros(len(rows) - 2)], bounds=(0, 0.8))
    if not solution.success:
        raise ValueError("세로 단면 정합이 수렴하지 않았습니다.")
    return rows, basis @ solution.x


def profile_metrics(depth, target):
    curve = depth[PROFILE_STRIP].mean(1)
    ref = target[PROFILE_STRIP].mean(1)
    return {
        "maeMm": float(abs(curve - ref).mean()),
        "slopeMae": float(abs(np.diff(curve - ref)).mean()),
        "peakSecondDifference": float(abs(np.diff(curve, 2)).max()),
        "profileMm": curve.tolist(),
    }


def falling_edge(line):
    """가장 큰 하강 기울기의 위치와 반치폭을 구한다. 잘린 봉우리는 제외한다."""
    peak = int(np.argmax(line))
    if line[peak] <= 0:
        return None
    half = line[peak] * 0.5
    left = np.flatnonzero(line[:peak] < half)
    right = np.flatnonzero(line[peak + 1 :] < half)
    if not len(left) or not len(right):
        return None
    a, b = left[-1], peak + 1 + right[0]
    low = a + (half - line[a]) / (line[a + 1] - line[a])
    high = b - (half - line[b]) / (line[b - 1] - line[b])
    return peak, float(high - low)


def fold_support(brightness, reference, before, after, common):
    """원화의 명암과 추정 깊이가 같은 하강선을 보이는 행만 고정해 두 메시를 비교한다."""
    fields = (brightness, reference, before, after)
    if any(field.shape != common.shape for field in fields) or common.shape != (
        414,
        414,
    ):
        raise ValueError("측면 두상 정합 좌표를 확인하세요.")
    gradients = [
        -gaussian_filter(field.astype(float), 1, order=(0, 1)) for field in fields
    ]
    rows = []
    for y in range(190, 240):
        if not common[y - 4 : y + 5, 144:189].all():
            continue
        rgb, ref, *meshes = [falling_edge(field[y, 148:185]) for field in gradients]
        if not rgb or not ref or abs(rgb[0] - ref[0]) > 2:
            continue
        rows.append(
            {
                "row": y,
                "brightnessX": 148 + rgb[0],
                "referenceX": 148 + ref[0],
                "referenceWidth": ref[1],
                "meshes": [
                    None if not edge else {"x": 148 + edge[0], "width": edge[1]}
                    for edge in meshes
                ],
            }
        )
    return rows


def crest_drop(x, y, z, *, upper=False):
    """r27.174 측면에서 높은 접힘만 낮춘다. 깊이 순서를 보존하도록 압축률을 1 미만으로 둔다."""
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((x - 148) / 10)
        * smooth((170 - x) / 8)
        * smooth((y - 177) / 12)
        * smooth((224 - y) / 12)
    )
    if upper:
        return 0.75 * weight * smooth((198 - y) / 5) * np.maximum(z - 83, 0)
    return 0.65 * weight * np.maximum(z - 85, 0)


def mirror_skin(vertices, faces):
    """중앙을 가로지르는 기존 면은 유지하고 왼쪽 피부의 삼각분할을 대칭 복사한다."""
    from scipy.spatial import cKDTree

    low = vertices[faces, 0].min(1)
    high = vertices[faces, 0].max(1)
    left = faces[(high <= 0) & (low < 0)]
    center = faces[((low < 0) & (high > 0)) | ((low == 0) & (high == 0))]
    keep = np.flatnonzero(vertices[:, 0] <= 0)
    source = vertices[keep]
    side = source[:, 0] < 0
    result = np.vstack((source, source[side] * ear.surface.REFLECTION))
    indices = np.full(len(vertices), -1, dtype=int)
    indices[keep] = np.arange(len(keep))
    mirrored = indices.copy()
    mirrored[keep[side]] = len(keep) + np.arange(side.sum())
    boundary = np.unique(center[vertices[center, 0] > 0])
    distances, match = cKDTree(result).query(vertices[boundary])
    if np.any(distances > 1e-8):
        raise ValueError("두상 중앙 경계의 대응점이 없습니다.")
    indices[boundary] = match
    return result, np.vstack((indices[left], indices[center], mirrored[left[:, ::-1]]))


def rebuild(part, aligned, taper=False, guide=None, sculpt=False):
    points, faces = part
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    depth, mask = ear.render(*part, aligned, ear.review.SIDE)
    if not mask[WINDOW].all():
        raise ValueError("가시 표면이 부족합니다.")
    if guide is not None:
        from scipy.ndimage import map_coordinates

        reference, valid, regional, sweep, compress, upper, profile = guide
        from scripts.head_helix_distort import edit_residual

        residual, _ = edit_residual(reference, valid, depth, mask)
        displacement = guided_shift(depth, residual, mask, regional=regional)
        # 한 단면의 각 층을 함께 이동해 접힘을 채우지 않는다.
        mirror = points.copy()
        mirror[:, 0] = -abs(points[:, 0])
        x, y, z = (mirror * 1000 @ axes.T + origin).T
        shift = map_coordinates(displacement, [y, x], order=1)
        result = points.copy()
        result[:, 0] += (
            np.sign(points[:, 0]) * shift * ear.fresh.head.smooth((z - 63) / 14) * 0.001
        )
        if profile:
            target = depth + residual
            rows, curve = fit_profile(depth, target)
            smooth = ear.fresh.head.smooth
            drop = (
                np.interp(y, rows, curve)
                * smooth((x - 148) / 10)
                * smooth((170 - x) / 8)
                * np.maximum(z - 83, 0)
            )
            result[:, 0] -= np.sign(points[:, 0]) * drop * 0.001
        if compress:
            mirror[:, 0] = -abs(result[:, 0])
            projected = (mirror * 1000 @ axes.T + origin).T
            result[:, 0] -= (
                np.sign(points[:, 0]) * crest_drop(*projected, upper=upper) * 0.001
            )
        if sweep:
            # 측면 투영에서 이륜의 높은 부분만 뒤로 이동한다. 두상 좌우에 같은 전후 변위를 준다.
            smooth = ear.fresh.head.smooth
            weight = (
                smooth((x - 146) / 14)
                * smooth((185 - x) / 17)
                * smooth((y - 176) / 12)
                * smooth((246 - y) / 12)
                * smooth((z - 86) / 6)
            )
            result[:, 2] -= 0.0028 * weight
        return result, faces

    import manifold3d as md

    window = WINDOW
    floor, top, ceiling = envelope(depth, taper or sculpt, sculpt)
    shape = md.Manifold(
        md.Mesh64(
            np.ascontiguousarray(points * 1000),
            np.ascontiguousarray(faces, dtype=np.uint64),
        )
    )
    slab = fill.section_solid(top, floor, origin, axes, window=window)
    clip = fill.section_solid(
        np.full_like(depth, 130), ceiling, origin, axes, window=window
    )
    combined = (shape + slab + slab.mirror((1, 0, 0))) - clip - clip.mirror((1, 0, 0))
    if combined.status() != md.Error.NoError or combined.is_empty():
        raise ValueError("피부 재구성에 실패했습니다.")
    mesh = combined.to_mesh64()
    vertices = mesh.vert_properties[:, :3] * 0.001
    triangles = np.array(mesh.tri_verts, dtype=int)
    if sculpt:
        return mirror_skin(vertices, triangles)
    return vertices, triangles


def opening_angles(first, last, point):
    """단면 선분이 가리지 않는 각도 구간을 반환한다. 얼굴 앞쪽 0°, 귀 바깥쪽 90°다."""
    a, b = (np.asarray(edge, dtype=float) - point for edge in (first, last))
    if (
        a.shape != b.shape
        or a.ndim != 2
        or a.shape[1] != 2
        or not len(a)
        or not np.isfinite([a, b]).all()
    ):
        raise ValueError("유효한 단면 선분이 필요합니다.")
    start, end = (np.arctan2(edge[:, 1], edge[:, 0]) for edge in (a, b))
    delta = (end - start + np.pi) % (2 * np.pi) - np.pi
    if np.any(np.abs(delta) >= np.pi - 1e-10) or np.any(
        np.linalg.norm([a, b], axis=2) < 1e-10
    ):
        raise ValueError("관측점이 단면 경계에 있습니다.")
    low = (start + np.minimum(delta, 0)) % (2 * np.pi)
    high = low + abs(delta)
    # 0도를 가로지르는 가림 구간도 포함해 한 바퀴만 검사한다.
    covered = 0.0
    openings = []
    for left, right in sorted(
        zip(np.r_[low - 2 * np.pi, low], np.r_[high - 2 * np.pi, high])
    ):
        if left > covered + 1e-8:
            openings.append([float(np.degrees(covered)), float(np.degrees(left))])
        covered = max(covered, right)
    if covered < 2 * np.pi - 1e-8:
        openings.append([float(np.degrees(covered)), 360.0])
    return openings


def section_openings(part, aligned, trace):
    """전체 두상 단면에서 각 공기층 중앙의 직선 시야만 검사한다. 곡선 통로는 판정하지 않는다."""
    points, faces = part
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    screen = (points * 1000 @ axes.T + origin)[:, [1, 0, 2]]
    sections = {}
    result = []
    for sample in trace:
        row, column = sample["row"], sample["column"]
        if row not in sections:
            first, last = ear.section_segments(screen, faces, row)
            sections[row] = (first[:, 1:], last[:, 1:])
        for lower, upper in sample["intervalsMm"]:
            midpoint = (lower + upper) / 2
            result.append(
                {
                    "row": row,
                    "column": column,
                    "depthMm": midpoint,
                    "openDegrees": opening_angles(*sections[row], (column, midpoint)),
                }
            )
    return result


def run(
    root,
    source,
    candidate,
    out,
    taper=False,
    guided=False,
    regional=False,
    sweep=False,
    compress=False,
    upper=False,
    profile=False,
    sculpt=False,
):
    views, archive, _ = ear.inputs(root, source)
    aligned = ear.cut.aligned_views(views)
    model = ear.geometry.parse_binary_model(
        (candidate / ear.stage.MODEL).read_bytes(), readonly=True
    )
    parts = [ear.surface.read_part(model, i)[2:4] for i in range(3)]
    guide = None
    compress = compress or upper
    regional = regional or sweep or compress or profile
    if guided or regional:
        slot = ear.review.SIDE
        with np.load(archive) as data:
            guide = (
                data[f"{ear.DEPTH_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{slot}"],
                regional,
                sweep,
                compress,
                upper,
                profile,
            )
    blob = ear.fresh.serialize(
        [rebuild(parts[0], aligned, taper, guide, sculpt), *parts[1:]]
    )
    saved = ear.geometry.parse_binary_model(blob, readonly=True)
    result = [ear.surface.read_part(saved, i)[2:4] for i in range(3)]
    pair = (parts[0], result[0])
    stats = fill.check_rebuilt(*pair)
    traces = [[], []]
    gaps = [
        fill.rear_clearance(part, aligned, layers=trace)
        for part, trace in zip(pair, traces, strict=True)
    ]
    stats.update(
        diagnosticOnly=True,
        taper=taper,
        sculpt=sculpt,
        guided=guided or regional,
        regional=regional,
        sweep=sweep,
        compress=compress,
        upper=upper,
        profile=profile,
        airLayers=traces,
        sectionOpenings=[
            section_openings(part, aligned, trace)
            for part, trace in zip(pair, traces, strict=True)
        ],
        clearanceChanged=[(a, b) for a, b in zip(*gaps, strict=True) if a != b],
        source=candidate.name,
    )
    scores = {}
    fixed = {}
    with np.load(archive) as data:
        for slot in ear.SLOTS:
            (before, m), (after, n) = [
                ear.render(*part, aligned, slot) for part in pair
            ]
            if np.any(m != n):
                raise ValueError("실루엣이 달라졌습니다.")
            common = m & data[f"{ear.cut.MASK_KEY}{slot}"]
            ref = data[f"{ear.DEPTH_KEY}{slot}"]
            fixed[slot] = fixed_contours(ref, before, after, common)
            scores[slot] = [ear.compare(ref, d, common) for d in (before, after)]
            if slot == ear.review.SIDE:
                fields = (ref, before, after)
                stats.update(
                    foldSupport=fold_support(
                        rim.mapped_brightness(root, archive), *fields, common
                    )
                )
                target = profile_target(before, ref, common)
                stats.update(
                    verticalProfile=[
                        profile_metrics(v, target) for v in (target, before, after)
                    ]
                )
                stats.update(
                    seamRoughness=[seam_roughness(field) for field in (before, after)],
                    zones=ear.side_errors(fields, common),
                    ridges=ear.ridge_errors(fields, common),
                )
    stats.update(
        headContours=scores,
        fixedContours=fixed,
        conchaSteps=[ear.concha_steps(part, aligned) for part in pair],
    )
    stats.update(bandCounts=[fill.band_counts(steps) for steps in stats["conchaSteps"]])
    out.mkdir(exist_ok=False)
    (out / ear.stage.MODEL).write_bytes(blob)
    ear.concha_chart(pair, aligned).save(out / ear.SECTION_CHART)
    stats.update(ear.fresh.draw(root, result, views, out))
    (out / ear.stage.METRICS).write_text(json.dumps(stats, indent=2, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "candidate", "out"):
        parser.add_argument(name, type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sculpt", action="store_true")
    mode.add_argument("--profile", action="store_true")
    mode.add_argument("--upper", action="store_true")
    mode.add_argument("--compress", action="store_true")
    mode.add_argument("--sweep", action="store_true")
    mode.add_argument("--regional", action="store_true")
    mode.add_argument("--guided", action="store_true")
    mode.add_argument("--taper", action="store_true")
    run(**vars(parser.parse_args()))
