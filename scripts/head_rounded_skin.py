"""연결된 두상 피부의 귓바퀴 곡선 재구성 실험. 등록하지 않는다."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.ndimage import gaussian_filter, gaussian_filter1d, map_coordinates
from scipy.sparse import csr_matrix
from scipy.spatial import cKDTree

from scripts import head_concha_fill as fill
from scripts import head_helix as helix
from scripts import head_mapped_ear as ear
from scripts import head_rim_sweep as rim


def fair_patch(points, faces, weight, strength_mm2=3.5):
    """작은 삼각형이 밀집한 지점에 더 큰 가중치를 주고 선택 밖의 정점은 고정한다."""
    from scipy.sparse import diags, eye
    from scipy.sparse.linalg import spsolve

    if (
        weight.shape != (len(points),)
        or not np.isfinite(weight).all()
        or np.any((weight < 0) | (weight > 1))
    ):
        raise ValueError("평활화 가중치를 확인하세요.")
    if not np.isfinite(strength_mm2) or strength_mm2 <= 0:
        raise ValueError("평활화 강도는 양수여야 합니다.")
    idx = np.flatnonzero(weight > 0)
    result = points.copy()
    if not len(idx):
        return result
    u, v = faces.ravel(), np.roll(faces, 1, axis=1).ravel()
    neighbors = csr_matrix((np.ones(len(u)), (u, v)), shape=(len(points), len(points)))[
        idx
    ]
    degree = neighbors.sum(1).A.ravel()
    if np.any(degree == 0):
        raise ValueError("연결되지 않은 정점이 있습니다.")
    lengths = np.linalg.norm(points[u] - points[v], axis=1) * 1000
    size = np.bincount(u, weights=lengths**2, minlength=len(points))[idx] / degree
    rate = weight[idx] * strength_mm2 / np.maximum(size, 0.0005)
    operator = diags(rate / degree) @ neighbors
    system = eye(len(idx), format="csr") + diags(rate) - operator[:, idx]
    for _ in range(2):
        result[idx] += spsolve(system, operator @ result - rate[:, None] * result[idx])
    return result


def patch_volume_mm3(points, faces):
    """경계가 고정된 동일 패치끼리 비교할 때만 부호 있는 부피의 차이를 사용한다."""
    triangles = np.asarray(points, dtype=float)[faces] * 1000
    cross = np.cross(triangles[:, 1], triangles[:, 2])
    return float(np.sum(triangles[:, 0] * cross) / 6)


def restore_patch_volume(source, smoothed, faces, weight):
    """평활화 변위의 완만한 성분을 되돌린다. 원래 부피를 복원할 수 없으면 중단한다."""
    from scipy.optimize import brentq

    active = weight > 0
    if not np.array_equal(source[~active], smoothed[~active]):
        raise ValueError("고정 영역이 이동했습니다.")
    patch = faces[active[faces].any(axis=1)]
    target = patch_volume_mm3(source, patch)
    if abs(target - patch_volume_mm3(smoothed, patch)) < 1e-8:
        return smoothed.copy()
    sigma_mm = 2.5
    tree = cKDTree(smoothed[active] * 1000)
    kernel = tree.sparse_distance_matrix(
        tree, 3 * sigma_mm, output_type="coo_matrix"
    ).tocsr()
    kernel.data = np.exp(-0.5 * (kernel.data / sigma_mm) ** 2)
    shift = (kernel @ (source - smoothed)[active]) / kernel.sum(1).A
    shift *= ear.fresh.head.smooth(weight[active, None] / 0.15)
    result = smoothed.copy()

    def difference(gain):
        result[active] = smoothed[active] + gain * shift
        return patch_volume_mm3(result, patch) - target

    if difference(0) * difference(2) > 0:
        raise ValueError("안전 범위에서 부피 복원 해를 찾지 못했습니다.")
    difference(brentq(difference, 0, 2))
    return result


def fair_lobule(part, aligned, preserve_volume=False):
    """r27.1의 연결된 두상에서 양쪽 귓불과 이륜 하단의 작은 접힘을 완화한다."""
    points, faces = part
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((x - 126) / 14)
        * np.maximum(
            smooth((180 - x) / 12), smooth((y - 255) / 8) * smooth((195 - x) / 8)
        )
        * smooth((y - 231) / 11)
        * smooth((275 - y) / 10)
        * smooth((z - 60) / 16)
    )
    result = fair_patch(points, faces, weight, strength_mm2=4.5)
    if preserve_volume:
        result = restore_patch_volume(points, result, faces, weight)
    return result, faces


ARCH_COLUMNS = np.arange(137, 186)


def arch_edge(field, mask):
    """이륜 위쪽에서 두상과 귀를 나누는 깊이 상승 경계를 찾는다."""
    from scipy.ndimage import gaussian_filter

    zone = np.s_[149:200, 133:190]
    if not mask[zone].all() or not np.isfinite(field[zone]).all():
        raise ValueError("이륜 상단의 깊이가 누락됐습니다.")
    slopes = np.diff(
        gaussian_filter(field.astype(float), 1)[153:196, ARCH_COLUMNS], axis=0
    )
    row = slopes.argmax(0)
    if np.any(slopes.max(0) <= 0) or np.any((row == 0) | (row == len(slopes) - 1)):
        raise ValueError("이륜 상승 경계를 확인할 수 없습니다.")
    return 153.5 + row


def fit_arch(part, original, aligned, reference, mask, front_mask, limit_mm=3):
    """정합된 두상에서 상단 경계를 옮긴 뒤 이륜을 다시 매핑해 깊이만 조절한다."""
    from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates

    from scripts import head_helix_distort as warp
    from scripts import head_side_contours as side

    points, faces = part
    slot = ear.review.SIDE
    origin, axes = ear.review.camera(slot, aligned)
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    center, camera = ear.review.camera(ear.review.FRONT, aligned)
    fx, fy, _ = (mirror * 1000 @ camera.T + center).T
    clearance = map_coordinates(
        distance_transform_edt(front_mask & front_mask[:, ::-1]), [fy, fx], order=1
    )
    depth, visible = ear.render(points, faces, aligned, slot)
    head = warp.head_map(mask, visible)
    target = arch_edge(reference, mask)
    gap = target - arch_edge(*warp.pull(depth, visible, head))
    yy, xx = np.indices(mask.shape)
    smooth = ear.fresh.head.smooth
    field = (
        np.interp(xx, ARCH_COLUMNS, gaussian_filter1d(gap, 2))
        * smooth((xx - 125) / 14)
        * smooth((203 - xx) / 18)
        * smooth((yy - 144) / 20)
        * smooth((207 - yy) / 22)
    )
    move = map_coordinates(
        warp.project_residual(field, mask, head)[0], [y, x], order=1
    ) * smooth((z - 54) / 15)
    result = points.copy()
    result[:, 1] += move * 0.8 * smooth((clearance - 1) / 5) * 0.001 / axes[1, 1]
    depth, visible = ear.render(result, faces, aligned, slot)
    reg, valid, coords, stats = warp.align(reference, mask, depth, visible)
    baseline, support, _, _ = warp.align(
        reference, mask, *ear.render(*original, aligned, slot)
    )
    if (
        not np.array_equal(valid, mask)
        or not np.array_equal(support, mask)
        or stats["both"]["edgePeakInnerMaePx"][0] > warp.MAX_EDGE_MAE_PX
    ):
        raise ValueError("상단 편집 전 이륜 정합을 확인하세요.")
    stats.update(
        archBeforePx=float(abs(gap).mean()),
        archAlignedPx=float(abs(target - arch_edge(reg, valid)).mean()),
    )
    if stats["archAlignedPx"] > 1:
        raise ValueError("이륜 상단 경계가 일치하지 않습니다.")
    ref, _, model = side.normalize([reference, baseline, reg], mask)
    height = yy - np.interp(xx, ARCH_COLUMNS, target)
    weight = (
        smooth((xx - 129) / 16)
        * smooth((202 - xx) / 16)
        * smooth((height + 1) / 5)
        * smooth((23 - height) / 10)
    )
    delta = (
        weight
        * limit_mm
        * np.tanh((ref - model) * np.ptp(np.percentile(baseline[mask], [2, 98])) / 6)
    )
    residual, coverage = warp.project_residual(delta, valid, coords)
    if np.any(coverage[155:211, 129:202] <= 0):
        raise ValueError("이륜 상단의 대응점이 부족합니다.")
    mirror[:, 1] = result[:, 1]
    sx, sy, sz = (mirror * 1000 @ axes.T + origin).T
    step = map_coordinates(gaussian_filter(residual, 2), [sy, sx], order=1) * smooth(
        (sz - 54) / 14
    )
    step *= np.tanh(np.maximum(0, clearance - 1.5) / np.maximum(6, 1.55 * abs(step)))
    result[:, 0] += np.sign(points[:, 0]) * step * 0.001
    band = (
        smooth((x - 117) / 15)
        * smooth((204 - x) / 14)
        * smooth((y - 149) / 15)
        * smooth((216 - y) / 16)
        * smooth((z - 55) / 15)
    )
    return (fair_patch(result, faces, band, 1.8), faces), stats


FRONT_RIM_ROWS = np.arange(184, 201)


def front_rim_edge(field, mask):
    """r27.1 정면에서 바깥 실루엣을 따라 내부의 첫 큰 상승 경계를 추적한다."""
    edges = []
    for row in FRONT_RIM_ROWS:
        start = int(mask[row].argmax()) + 2
        line = field[row, start:95]
        if (
            len(line) < 4
            or not mask[row, start:95].all()
            or not np.isfinite(line).all()
        ):
            raise ValueError("정면 이륜 단면의 대응이 누락됐습니다.")
        slopes = np.diff(line)
        peak = 1 + slopes[1:].argmax()
        if (
            slopes[peak] <= 0
            or slopes[peak] <= slopes[peak - 1]
            or peak == len(slopes) - 1
        ):
            raise ValueError("정면 이륜 경계가 불분명합니다.")
        edges.append(start + peak + 0.5)
    if np.max(abs(np.diff(edges))) > 3:
        raise ValueError("정면 이륜 경계가 불연속입니다.")
    return np.array(edges)


# r27.1의 414px 투영에서 한 픽셀 단위의 경계 양자화를 허용한다.
FRONT_MEAN_LIMIT_PX = 1.0
FRONT_PEAK_LIMIT_PX = 2.0


def protect_front_rim(reference, anchor, candidate):
    """정면 이륜의 평균과 최대 오차를 검사하고 작은 단면 변화는 보고서에 남긴다."""
    target = front_rim_edge(*reference)
    before = abs(target - front_rim_edge(*anchor))
    after = abs(target - front_rim_edge(*candidate))
    if after.mean() > max(FRONT_MEAN_LIMIT_PX, before.mean()) or after.max() > max(
        FRONT_PEAK_LIMIT_PX, before.max()
    ):
        raise ValueError("정면 이륜 구조선이 기준 후보보다 멀어졌습니다.")
    return {
        "beforePx": float(before.mean()),
        "afterPx": float(after.mean()),
        "rows": len(target),
        "peakPx": float(after.max()),
        "worseRows": int((after > before).sum()),
    }


FRONT_EAR_WINDOW = np.s_[169:270, :108]


def outline_displacement(mask, visible, x, y):
    """정면 양쪽에 공통인 영역에서 실루엣 부족분을 외곽 법선 방향으로 분산한다."""
    from scipy.ndimage import distance_transform_edt, gaussian_filter, map_coordinates

    safe = mask & mask[:, ::-1]
    if not safe[FRONT_EAR_WINDOW].any() or not visible[FRONT_EAR_WINDOW].any():
        raise ValueError("정면 귀 실루엣이 누락됐습니다.")
    target = distance_transform_edt(safe)
    current = distance_transform_edt(visible)
    dy, dx = np.gradient(gaussian_filter(target, 1.6))

    def sample(field):
        return map_coordinates(field, [y, x], order=1)

    nx, ny = sample(dx), sample(dy)
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((y - 157) / 14)
        * smooth((277 - y) / 10)
        * smooth((101 - x) / 12)
        * smooth((11 - sample(current)) / 9)
    )
    missing = gaussian_filter(np.maximum(0, target - current), 1.2)
    move = 0.75 * weight * sample(missing) / np.maximum(0.3, np.hypot(nx, ny))
    return -nx * move, -ny * move


LOWER_ROWS = slice(226, 241)
LOWER_OUTER = slice(154, 178)
LOWER_INNER = slice(176, 191)


def lower_edges(field, valid):
    """r27.1 정합 측면의 하강·상승 경계를 반 픽셀 단위로 추적한다."""

    def edge(columns, sign):
        sample = field[LOWER_ROWS, columns]
        if (
            sample.shape != (15, columns.stop - columns.start)
            or not valid[LOWER_ROWS, columns].all()
            or not np.isfinite(sample).all()
        ):
            raise ValueError("이개강 단면의 깊이가 누락됐습니다.")
        slope = sign * np.diff(sample, axis=1)
        if np.any(slope.max(axis=1) <= 0):
            raise ValueError("이개강 경계를 확인할 수 없습니다.")
        return columns.start + 0.5 + slope.argmax(axis=1)

    edges = np.column_stack((edge(LOWER_OUTER, -1), edge(LOWER_INNER, 1)))
    if np.any(edges[:, 0] >= edges[:, 1]):
        raise ValueError("이개강 경계가 교차합니다.")
    return edges


def lower_errors(target, measured):
    delta = measured - target
    return {
        "outerPx": float(abs(delta[:, 0]).mean()),
        "innerPx": float(abs(delta[:, 1]).mean()),
        "widthPx": float(abs(np.diff(delta, axis=1)).mean()),
        "peakPx": float(abs(delta).max()),
    }


def fit_lower_concha(part, aligned, reference, mask):
    """정합을 검증하고 이개강 하단의 폭과 양쪽 경계가 함께 개선되는 이동만 반환한다."""
    from scripts import head_helix_distort as warp

    slot = ear.review.SIDE
    points, faces = part
    depth, visible = ear.render(*part, aligned, slot)
    _, stats = warp.edit_residual(reference, mask, depth, visible)
    current, valid, _, _ = warp.align(reference, mask, depth, visible)
    target = lower_edges(reference, mask)
    before = lower_errors(target, lower_edges(current, valid))
    origin, axes = ear.review.camera(slot, aligned)
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    weight = np.exp(
        -0.5 * (((x - 166) / 7) ** 2 + ((y - 235) / 5) ** 2)
    ) * ear.fresh.head.smooth((z - 64) / 10)
    best = None
    trials = []
    for dx, dy in ((0, 1), (0.5, 1), (0.5, 0.75), (1, 1), (0.5, 1.25)):
        q = points.copy()
        q[:, 1] += weight * dy * 0.001 / axes[1, 1]
        q[:, 2] += weight * dx * 0.001 / axes[0, 2]
        field, support, _, _ = warp.align(
            reference, mask, *ear.render(q, faces, aligned, slot)
        )
        if not np.array_equal(support, mask):
            continue
        after = lower_errors(target, lower_edges(field, support))
        trials.append({"dx": dx, "dy": dy, "errors": after})
        if (
            any(after[key] > before[key] for key in before)
            or after["widthPx"] >= before["widthPx"]
        ):
            continue
        score = sum(after.values())
        if best is None or score < best[0]:
            best = score, q, trials[-1]
    if best is None:
        raise ValueError("이개강 하단 폭과 경계를 함께 개선한 후보가 없습니다.")
    stats.update(lowerBefore=before, lowerTrials=trials, lowerSelected=best[2])
    return (best[1], faces), stats


def round_concha(part, aligned, sigma_px=3.0):
    """측면 전체 피부 깊이에서 이주와 이개강의 국소 요철만 완화한다. 배경은 평균에서 제외한다."""
    if not np.isfinite(sigma_px) or sigma_px <= 0:
        raise ValueError("평활 반경은 양수여야 합니다.")
    points, faces = part
    slot = ear.review.SIDE
    depth, mask = ear.render(points, faces, aligned, slot)
    valid = mask & np.isfinite(depth)
    support = gaussian_filter(valid.astype(float), sigma_px)
    blurred = gaussian_filter(np.where(valid, depth, 0.0), sigma_px)
    delta = np.zeros_like(support)
    delta[valid] = blurred[valid] / support[valid] - depth[valid]
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    origin, axes = ear.review.camera(slot, aligned)
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((x - 150) / 12)
        * smooth((194 - x) / 12)
        * smooth((y - 199) / 14)
        * smooth((253 - y) / 13)
        * smooth((z - 58) / 7)
    )
    # r27.1 측면 이주 뿌리에 집중하고 대이륜과 귓불의 구조선을 보호한다.
    weight *= np.exp(-0.5 * (((x - 184) / 5) ** 2 + ((y - 224) / 5) ** 2))
    active = weight > 0
    if (
        not active.any()
        or not map_coordinates(
            valid.astype(float), [y[active], x[active]], order=1
        ).any()
    ):
        raise ValueError("이개강을 덮는 측면 깊이가 없습니다.")
    shift = map_coordinates(delta, [y[active], x[active]], order=1)
    result = points.copy()
    result[active, 0] += 0.001 * np.sign(points[active, 0]) * weight[active] * shift
    return result, faces


def blend_concha_root(part, aligned, *, lock_bowl=False):
    """414px 정면에서 이주와 이개강의 깊이에 따라 반대 방향으로 펼쳐 가림을 줄인다."""
    points, faces = part
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    origin, axes = ear.review.camera(ear.review.FRONT, aligned)
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((x - 77) / 13)
        * smooth((111 - x) / 12)
        * smooth((y - 201) / 15)
        * smooth((257 - y) / 15)
        * smooth((z + 39) / 13)
        * smooth((9 - z) / 13)
    )
    result = points.copy()
    # 측면에 노출되는 깊은 층은 이동량을 줄여 이개강의 볼륨을 보존한다.
    if lock_bowl:
        weight *= smooth((z + 18) / 7)
        shift = 0.0036
    else:
        weight *= 0.15 + 0.85 * smooth((z + 21) / 9)
        shift = 0.003
    result[:, 0] -= np.sign(points[:, 0]) * shift * weight * np.tanh((z + 21) / 9)
    return result, faces


def soften_front_groove(part, aligned):
    """414px 두상 정합 좌표에서 이륜 안쪽의 급격한 깊이 변화를 양쪽에 대칭으로 완화한다."""
    points, faces = part
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    smooth = ear.fresh.head.smooth
    weight = smooth((y - 183) / 20) * smooth((242 - y) / 18) * smooth((z - 69) / 10)
    ridge = np.exp(-0.5 * ((x - 161) / 6) ** 2)
    groove = np.exp(-0.5 * ((x - 147) / 5) ** 2)
    result = points.copy()
    result[:, 0] -= 0.002 * np.sign(points[:, 0]) * (ridge - 0.9 * groove) * weight
    return result, faces


def fit_front_outline(part, aligned, mask):
    """전체 피부의 좌우 대응 정점만 이동하고 안쪽 구조선은 저장 전 재검사한다."""
    points, faces = part
    slot = ear.review.FRONT
    _, visible = ear.render(points, faces, aligned, slot)
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    origin, axes = ear.review.camera(slot, aligned)
    x, y, _ = (mirror * 1000 @ axes.T + origin).T
    dx, dy = outline_displacement(mask, visible, x, y)
    result = points.copy()
    result[:, 0] -= np.sign(points[:, 0]) * dx * 0.001 / axes[0, 0]
    result[:, 1] += dy * 0.001 / axes[1, 1]
    return result, faces


def fit_front_rim(part, aligned, reference, mask):
    """정면 원화와 연결된 피부의 구조선을 대응시켜 상부 덮임을 줄인다."""
    points, faces = part
    slot = ear.review.FRONT
    depth, visible = ear.render(points, faces, aligned, slot)
    target = front_rim_edge(reference, mask)
    current = front_rim_edge(depth, visible)
    gap = target - current
    # 안쪽 감쇠 구간에서 좌우 정점의 순서가 바뀌지 않게 한다.
    if np.max(abs(gap)) * 1.5 >= 23:
        raise ValueError("정면 이륜 이동 범위를 확인하세요.")
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    origin, axes = ear.review.camera(slot, aligned)
    fx, y, _ = (mirror * 1000 @ axes.T + origin).T
    center, camera = ear.review.camera(ear.review.SIDE, aligned)
    x = (mirror * 1000 @ camera.T + center)[:, 0]
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((y - 170) / 16)
        * smooth((221 - y) / 20)
        * smooth((103 - fx) / 23)
        * smooth((fx - 60) / 10)
        * smooth((x - 153) / 22)
        * smooth((225 - x) / 24)
    )
    delta = np.interp(y, FRONT_RIM_ROWS, gaussian_filter1d(gap, 2)) * weight
    result = points.copy()
    result[:, 0] -= np.sign(points[:, 0]) * delta * 0.001 / axes[0, 0]
    return (result, faces), {"frontEdgeBeforePx": float(abs(gap).mean())}


def fair_upper_ear(part, aligned):
    """r27.1의 귓불을 고정하고 이륜 뿌리와 바깥 띠의 접힘을 순차적으로 완화한다."""
    points, faces = part
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    smooth = ear.fresh.head.smooth
    upper = (
        smooth((x - 115) / 12)
        * smooth((207 - x) / 14)
        * smooth((y - 139) / 15)
        * smooth((227 - y) / 16)
        * smooth((z - 53) / 10)
    )
    root = (
        upper
        * smooth((x - 136) / 12)
        * smooth((194 - x) / 14)
        * smooth((190 - y) / 10)
        * smooth((91 - z) / 12)
    )
    rim_band = upper * smooth((166 - x) / 8) * smooth((x - 128) / 7)
    result = fair_patch(points, faces, upper, 3)
    result = fair_patch(result, faces, root, 24)
    result = restore_patch_volume(points, result, faces, upper)
    result = fair_patch(result, faces, rim_band, 2)
    return restore_patch_volume(points, result, faces, upper), faces


def fold_angles(points, faces):
    """폐곡면에서 두 면이 공유하는 모서리 중점과 법선 사이 각도를 반환한다."""
    tri = points[faces]
    normals = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    lengths = np.linalg.norm(normals, axis=1)
    if not np.isfinite(lengths).all() or np.any(lengths <= 0):
        raise ValueError("퇴화한 면의 접힘은 측정할 수 없습니다.")
    normals = normals / lengths[:, None]
    edges = np.stack([faces.ravel(), np.roll(faces, 1, axis=1).ravel()], 1)
    edges.sort(1)
    order = np.lexsort(edges.T)
    unique = edges[order[::2]]
    if not np.array_equal(unique, edges[order[1::2]]) or np.any(
        np.all(unique[1:] == unique[:-1], axis=1)
    ):
        raise ValueError("폐곡면의 모서리 연결을 확인하세요.")
    first, second = order.reshape(-1, 2).T // 3
    cosines = (normals[first] * normals[second]).sum(1)
    return points[unique].mean(1), np.degrees(np.arccos(np.clip(cosines, -1, 1)))


def ear_folds(part, aligned):
    """동일한 측면 카메라에서 이륜 상단과 귓불의 각도를 별도로 기록한다."""
    mid, angles = fold_angles(*part)
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    x, y, z = (mid * 1000 @ axes.T + origin).T
    regions = {"upper": (130, 195, 155, 213), "lobule": (145, 186, 242, 269)}
    report = {}
    for name, (left, right, top, bottom) in regions.items():
        values = angles[(x > left) & (x < right) & (y > top) & (y < bottom) & (z > 62)]
        if not values.size:
            raise ValueError("접힘 검사 영역에 모서리가 없습니다.")
        report[name] = {
            "edges": len(values),
            "over45": int((values > 45).sum()),
            "maxDeg": float(values.max()),
            "p95Deg": float(np.percentile(values, 95)),
        }
    return report


def soften(points, faces, x, y, z):
    """두상 전체의 인접 관계를 유지하며 이륜과 주변에만 평활화를 적용한다."""
    p, f = points, faces
    s = ear.fresh.head.smooth
    idx = np.flatnonzero((x > 116) & (x < 212) & (y > 158) & (y < 274) & (z > 54))
    u, v = f.ravel(), np.roll(f, 1, axis=1).ravel()
    A = csr_matrix((np.ones(len(u)), (u, v)), shape=(len(p), len(p)))[idx]
    A = A.multiply(1 / A.sum(1).A).tocsr()
    w = (
        s((x - 118) / 10)
        * s((198 - x) / 14)
        * s((y - 176) / 10)
        * s((274 - y) / 10)
        * s((z - 56) / 19)
    )
    q = p.copy()
    for _ in range(85):
        q[idx] += 0.45 * w[idx, None] * (A @ q - q[idx])

    return q, idx


def contours(q, idx, axes, origin):
    """정합된 r27.1 측면의 이륜과 대이륜, 이개강, 이주를 곡선으로 지정한다."""
    a, o = axes, origin
    s = ear.fresh.head.smooth
    mirror = q.copy()
    mirror[:, 0] = -abs(q[:, 0])
    x, y, z = (mirror * 1000 @ a.T + o).T

    def line(nodes, width):
        t = np.arange(len(nodes))
        xy = CubicSpline(t, nodes)(np.linspace(0, t[-1], 800))
        dist = cKDTree(xy).query(np.c_[x[idx], y[idx]])[0]
        return np.exp(-0.5 * (dist / width) ** 2)

    g = line(
        [
            (178, 207),
            (178, 197),
            (173, 188),
            (163, 183),
            (154, 184),
            (145, 191),
            (140, 202),
            (140, 217),
            (146, 230),
            (155, 240),
            (163, 245),
        ],
        2.9,
    )
    h = line(
        [
            (184, 203),
            (181, 190),
            (172, 180),
            (158, 176),
            (145, 180),
            (136, 189),
            (132, 206),
            (134, 222),
            (142, 236),
            (155, 249),
            (172, 257),
            (181, 256),
        ],
        5,
    )
    bowl = line(
        [(176, 207), (164, 214), (158, 223), (162, 233), (173, 235), (182, 240)], 3
    )
    fold = line([(181, 213), (169, 222), (166, 227)], 3.3)
    rise = line([(151, 230), (151, 215), (157, 207), (174, 201)], 5)
    delta = (-3.6 * g + 1.5 * h - 1.2 * bowl + 0.9 * fold + 1.6 * rise) * s(
        (z[idx] - 68) / 16
    )
    out = q.copy()
    out[idx, 0] += np.sign(q[idx, 0]) * delta * s((y[idx] - 176) / 8) * 0.001
    lip = line([(174, 232), (184, 238), (183, 231), (180, 224), (182, 217)], 2.6)
    rootarc = line([(186, 218), (184, 224), (188, 236), (188, 244)], 3.2)
    out[idx, 0] += (
        np.sign(q[idx, 0])
        * (-0.85 * lip + 0.7 * rootarc)
        * s((z[idx] - 60) / 10)
        * 0.001
    )

    return out, x, y


def reshape(part, aligned):
    p, f = part
    o, a = ear.review.camera(ear.review.SIDE, aligned)
    mirror = p.copy()
    mirror[:, 0] = -abs(p[:, 0])
    x, y, z = (mirror * 1000 @ a.T + o).T
    q, idx = soften(p, f, x, y, z)
    out, x, y = contours(q, idx, a, o)
    s = ear.fresh.head.smooth

    def extent(points):
        screen = (points * 1000 @ a.T + o)[:, [1, 0, 2]]
        v = screen[f, 0]
        lo = v.min(1)
        hi = v.max(1)
        return np.array(
            [
                ear.section_segments(screen, f[(lo <= j) & (hi > j)], j)[0][:, 2].max()
                for j in range(155, 277)
            ]
        )

    high = extent(p)
    prev = extent(out)
    delta = np.minimum(gaussian_filter1d(high - prev, 1.5), high - prev - 0.12)

    gate = s((y - 177) / 10) * s((269 - y) / 10) * s((198 - x) / 12) * s((x - 119) / 10)
    correction = np.interp(y, np.arange(155, 277), delta)
    out[:, 0] += (
        np.sign(out[:, 0])
        * correction
        * s((abs(out[:, 0]) * 1000 - np.interp(y, np.arange(155, 277), prev) + 13) / 13)
        * gate
        * 0.001
    )

    return out, f


def refine_ends(part, aligned, reference, valid, fit_helix):
    """상하 접합부에만 평활화를 적용하고 이주와 귓불의 깊이를 원화 굴곡으로 보정한다."""
    from scipy.ndimage import gaussian_filter, map_coordinates

    from scripts.head_helix_distort import edit_residual

    points, faces = part
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    reflected = points.copy()
    reflected[:, 0] = -abs(points[:, 0])
    x, y, z = (reflected * 1000 @ axes.T + origin).T
    smooth = ear.fresh.head.smooth
    upper = (
        smooth((y - 145) / 13)
        * smooth((186 - y) / 10)
        * smooth((x - 120) / 14)
        * smooth((224 - x) / 24)
    )
    lower = (
        smooth((y - 245) / 15)
        * smooth((298 - y) / 19)
        * smooth((x - 156) / 17)
        * smooth((236 - x) / 22)
    )
    weight = (upper + lower) * smooth((z - 39) / 18)
    selected = np.flatnonzero(weight)
    source, target = faces.ravel(), np.roll(faces, 1, axis=1).ravel()
    graph = csr_matrix(
        (np.ones(len(source)), (source, target)), shape=(len(points), len(points))
    )[selected]
    graph = graph.multiply(1 / graph.sum(1).A).tocsr()
    result = points.copy()
    for _ in range(18):
        result[selected] += (
            0.42 * weight[selected, None] * (graph @ result - result[selected])
        )
    result, faces = align_ridges((result, faces), aligned)
    if fit_helix:
        result, faces = helix.fit((result, faces), aligned, reference, valid)
    reflected = result.copy()
    reflected[:, 0] = -abs(result[:, 0])
    x, y, z = (reflected * 1000 @ axes.T + origin).T
    depth, mask = ear.render(result, faces, aligned, ear.review.SIDE)
    residual, registration = edit_residual(reference, valid, depth, mask)
    delta = map_coordinates(gaussian_filter(residual, 2), [y, x], order=1)
    influence = (
        smooth((x - 153) / 12)
        * smooth((201 - x) / 10)
        * smooth((y - 197) / 13)
        * smooth((260 - y) / 12)
        * smooth((z - 58) / 14)
    )
    result[:, 0] += (
        np.sign(points[:, 0])
        * influence
        * np.clip(delta, -3, 3)
        * (0.00095 + 0.00078 * np.exp(-(((x - 184) / 8) ** 2) - ((y - 224) / 14) ** 2))
    )
    return (result, faces), registration


def ridge_offset(x, y, z):
    """r27.1 측면 정합 좌표에서 측정한 능선 간격을 보간한다. 반환 단위는 화면 픽셀이다."""
    from scipy.interpolate import PchipInterpolator

    rows = [188, 198, 205, 210, 215, 220, 225, 230, 235, 240, 249]
    height = np.clip(y, rows[0], rows[-1])
    displacement = PchipInterpolator(rows, [0, 6, 9, 7, 5, 5, 3, 2, 1, 0, 0])(height)
    center = PchipInterpolator(
        rows, [160, 162, 160, 155, 152, 150, 151, 153, 158, 170, 172]
    )(height)
    smooth = ear.fresh.head.smooth
    inner = np.exp(-0.5 * ((x - center) / 9) ** 2) * smooth((z - 72) / 14)
    outer = (
        np.exp(-0.5 * ((x - 135) / 7) ** 2)
        * smooth((y - 171) / 17)
        * smooth((254 - y) / 17)
        * smooth((z - 75) / 14)
        * np.exp(-0.5 * ((y - 210) / 21) ** 2)
    )
    return displacement * inner - 3.2 * outer


def align_ridges(part, aligned):
    """정면 폭과 높이를 유지하며 좌우 피부의 앞뒤 위치만 바꾼다."""
    points, faces = part
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    reflected = points.copy()
    reflected[:, 0] = -abs(points[:, 0])
    screen = (reflected * 1000 @ axes.T + origin).T
    result = points.copy()
    result[:, 2] += ridge_offset(*screen) * 0.001 / axes[0, 2]
    return result, faces


def reduce_projection(
    part,
    original,
    aligned,
    reference,
    valid,
    protect_peak,
    tragus=False,
    bowl=False,
    upper=False,
    interior=False,
    lobule_profile_fit=False,
):
    """현재 두상을 다시 정합해 이륜 주변의 돌출을 보정한다."""
    from scipy.ndimage import gaussian_filter, map_coordinates

    from scripts.head_helix_distort import edit_residual

    points, faces = part
    origin, axes = ear.review.camera(ear.review.SIDE, aligned)
    reflected = points.copy()
    reflected[:, 0] = -abs(points[:, 0])
    x, y, z = (reflected * 1000 @ axes.T + origin).T
    depth, mask = ear.render(points, faces, aligned, ear.review.SIDE)
    baseline = ear.render(*original, aligned, ear.review.SIDE)
    residual, stats = edit_residual(
        reference,
        valid,
        depth,
        mask,
        baseline=baseline,
        tragus=tragus,
        bowl=bowl,
        upper=upper,
        interior=interior,
        lobule_profile_fit=lobule_profile_fit,
    )
    if tragus or bowl or upper or interior or lobule_profile_fit:
        delta = map_coordinates(
            gaussian_filter(residual, 1.2 if lobule_profile_fit else 1.1),
            [y, x],
            order=1,
        )
        if upper or interior or lobule_profile_fit:
            # 기존 정면 실루엣에 접근할수록 바깥 방향 이동을 제한한다.
            from scipy.ndimage import distance_transform_edt

            front = ear.review.FRONT
            silhouette = ear.fresh.render([part], aligned, front) > 0
            center, camera = ear.review.camera(front, aligned)
            fx, fy, _ = (reflected * 1000 @ camera.T + center).T
            clearance = map_coordinates(
                distance_transform_edt(silhouette & silhouette[:, ::-1]),
                [fy, fx],
                order=1,
            )
            delta = np.minimum(
                delta,
                np.maximum(clearance - (1.2 if lobule_profile_fit else 2), 0)
                / np.linalg.norm(camera[0]),
            )
        result = points.copy()
        result[:, 0] += (
            np.sign(points[:, 0])
            * delta
            * ear.fresh.head.smooth((z - (61 if lobule_profile_fit else 56)) / 10)
            * 0.001
        )
        stats.update(
            tragus=tragus,
            bowl=bowl,
            upper=upper,
            interior=interior,
            lobuleProfileFit=lobule_profile_fit,
        )
        return (result, faces), stats
    delta = map_coordinates(gaussian_filter(residual, 2), [y, x], order=1)
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((x - 131) / 14)
        * smooth((196 - x) / 15)
        * smooth((y - 176) / 13)
        * smooth((265 - y) / 14)
        * smooth((z - 61) / 15)
    )
    if protect_peak:
        peak = np.interp(y, np.arange(len(depth)), np.where(mask, depth, 0).max(1))
        weight *= smooth((peak - z - 0.75) / 4)
    else:
        weight *= smooth((x - 136) / 11) * smooth((y - 177) / 10)
    result = points.copy()
    result[:, 0] += np.sign(points[:, 0]) * delta * weight * 0.001
    stats.update(protectPeak=protect_peak)
    return (result, faces), stats


def run(
    root,
    source,
    candidate,
    out,
    fit_helix=False,
    inward=False,
    protect_peak=False,
    tragus=False,
    bowl=False,
    upper=False,
    interior=False,
    lobule_profile_fit=False,
    ridge=False,
    lobule=False,
    fair=False,
    fair_volume=False,
    fair_upper=False,
    arch=False,
    arch_strong=False,
    relax_rear=False,
    front_rim=False,
    front_anchor=None,
    front_outline=False,
    front_groove=False,
    concha_root=False,
    shallow_root=False,
    concha_sigma=None,
    lower_concha=False,
):
    views, archive, _ = ear.inputs(root, source)
    aligned = ear.cut.aligned_views(views)
    model = ear.geometry.parse_binary_model(
        (candidate / ear.stage.MODEL).read_bytes(), readonly=True
    )
    parts = [ear.surface.read_part(model, i)[2:4] for i in range(3)]
    slot = ear.review.SIDE
    with np.load(archive) as data:
        if lower_concha:
            skin, registration = fit_lower_concha(
                parts[0],
                aligned,
                data[f"{ear.DEPTH_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{slot}"],
            )
            if front_anchor is None:
                front_anchor = candidate
        elif front_groove or concha_root or shallow_root or concha_sigma is not None:
            if concha_sigma is not None:
                skin = round_concha(parts[0], aligned, concha_sigma)
            elif front_groove:
                skin = soften_front_groove(parts[0], aligned)
            else:
                skin = blend_concha_root(parts[0], aligned, lock_bowl=shallow_root)
            registration = None
            if front_anchor is None:
                front_anchor = candidate
        elif front_outline:
            front = ear.review.FRONT
            skin = fit_front_outline(
                parts[0], aligned, data[f"{ear.cut.MASK_KEY}{front}"]
            )
            registration = None
            if front_anchor is None:
                front_anchor = candidate
        elif front_rim:
            front = ear.review.FRONT
            skin, registration = fit_front_rim(
                parts[0],
                aligned,
                data[f"{ear.DEPTH_KEY}{front}"],
                data[f"{ear.cut.MASK_KEY}{front}"],
            )
        elif relax_rear:
            from scripts import head_rear_gradient

            skin = head_rear_gradient.relax_rear(parts[0], aligned)
            registration = None
        elif arch or arch_strong:
            skin, registration = fit_arch(
                parts[0],
                rim.read_skin(source),
                aligned,
                data[f"{ear.DEPTH_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{ear.review.FRONT}"],
                limit_mm=7 if arch_strong else 3,
            )
        elif fair_upper:
            skin = fair_upper_ear(parts[0], aligned)
            registration = None
        elif fair or fair_volume:
            skin = fair_lobule(parts[0], aligned, preserve_volume=fair_volume)
            registration = None
        elif lobule:
            from scripts.head_helix_distort import move_lobule

            skin, registration = move_lobule(
                parts[0],
                aligned,
                data[f"{ear.DEPTH_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{ear.review.FRONT}"],
            )
        elif ridge:
            from scripts.head_helix_distort import move_ridge

            skin, registration = move_ridge(
                parts[0],
                aligned,
                data[f"{ear.DEPTH_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{slot}"],
            )
        elif (
            inward
            or protect_peak
            or tragus
            or bowl
            or upper
            or interior
            or lobule_profile_fit
        ):
            skin, registration = reduce_projection(
                parts[0],
                rim.read_skin(source),
                aligned,
                data[f"{ear.DEPTH_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{slot}"],
                protect_peak,
                tragus,
                bowl,
                upper,
                interior,
                lobule_profile_fit,
            )
        else:
            skin, registration = refine_ends(
                reshape(parts[0], aligned),
                aligned,
                data[f"{ear.DEPTH_KEY}{slot}"],
                data[f"{ear.cut.MASK_KEY}{slot}"],
                fit_helix,
            )
    blob = ear.fresh.serialize([skin, *parts[1:]])
    saved = ear.geometry.parse_binary_model(blob, readonly=True)
    result = [ear.surface.read_part(saved, i)[2:4] for i in range(3)]
    stats = fill.check_rebuilt(parts[0], result[0])
    if (
        fair
        or fair_volume
        or fair_upper
        or arch
        or arch_strong
        or relax_rear
        or front_rim
        or front_outline
        or front_groove
        or concha_root
        or shallow_root
        or concha_sigma is not None
        or lower_concha
    ):
        stats.update(
            earFolds=[ear_folds(item, aligned) for item in (parts[0], result[0])],
            volumeDeltaMm3=patch_volume_mm3(*result[0]) - patch_volume_mm3(*parts[0]),
            preserveVolume=fair_volume or fair_upper,
        )
    stats.update(
        diagnosticOnly=True, source=candidate.name, preEditRegistration=registration
    )
    original = rim.read_skin(source)
    stats["mapped"], overlay = ear.cut.mapped_scores(result, views, archive)
    with np.load(archive) as data:
        if front_outline:
            mask = data[f"{ear.cut.MASK_KEY}{front}"]
            safe = mask & mask[:, ::-1]
            missing = []
            mismatch = []
            for part in (parts[0], result[0]):
                _, visible = ear.render(*part, aligned, front)
                missing.append(int((safe & ~visible)[FRONT_EAR_WINDOW].sum()))
                difference = safe ^ visible
                mismatch.append(
                    int(
                        difference[FRONT_EAR_WINDOW].sum()
                        + difference[:, ::-1][FRONT_EAR_WINDOW].sum()
                    )
                )
            if mismatch[1] >= mismatch[0]:
                raise ValueError("정면 실루엣의 누락과 초과를 확인하세요.")
            stats.update(frontMissingPx=missing, frontMismatchPx=mismatch)
        if front_anchor is not None:
            front = ear.review.FRONT
            stats["frontProtection"] = protect_front_rim(
                (data[f"{ear.DEPTH_KEY}{front}"], data[f"{ear.cut.MASK_KEY}{front}"]),
                ear.render(*rim.read_skin(front_anchor), aligned, front),
                ear.render(*result[0], aligned, front),
            )
        if front_rim:
            target = front_rim_edge(
                data[f"{ear.DEPTH_KEY}{front}"], data[f"{ear.cut.MASK_KEY}{front}"]
            )
            measured = front_rim_edge(*ear.render(*result[0], aligned, front))
            stats.update(frontEdgeAfterPx=float(abs(target - measured).mean()))
        if (
            relax_rear
            or front_rim
            or front_outline
            or front_groove
            or concha_root
            or shallow_root
            or concha_sigma is not None
            or lower_concha
        ):
            rear = ear.review.REAR
            initial, m = ear.render(*parts[0], aligned, rear)
            final, n = ear.render(*result[0], aligned, rear)
            stats["rearDirections"] = fill.rear_directions(
                (data[f"{ear.DEPTH_KEY}{rear}"], initial, final),
                m & n & data[f"{ear.cut.MASK_KEY}{rear}"],
            )
        stats["headContours"] = {}
        from scripts.head_fold_review import fixed_contours

        stats["fixedContours"] = {}
        for slot in ear.SLOTS:
            before, m = ear.render(*original, aligned, slot)
            after, n = ear.render(*result[0], aligned, slot)
            reference = data[f"{ear.DEPTH_KEY}{slot}"]
            common = m & n & data[f"{ear.cut.MASK_KEY}{slot}"]
            stats["fixedContours"][slot] = fixed_contours(
                reference, before, after, common
            )
            stats["headContours"][slot] = [
                ear.compare(reference, field, common) for field in (before, after)
            ]
            if slot == ear.review.SIDE:
                fields = (reference, before, after)
                target = helix.trace(reference, common)
                stats["helixProfiles"] = [
                    helix.compare(target, helix.trace(field, common))
                    for field in fields
                ]
                stats.update(
                    zones=ear.side_errors(fields, common),
                    ridges=ear.ridge_errors(fields, common),
                )
    out.mkdir(exist_ok=False)
    (out / ear.stage.MODEL).write_bytes(blob)
    overlay.save(out / ear.cut.MAPPED_CHART)
    stats.update(ear.fresh.draw(root, result, views, out))
    (out / ear.stage.METRICS).write_text(json.dumps(stats, indent=2, allow_nan=False))
    print(stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "candidate", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--front-anchor", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--fit-helix", action="store_true")
    mode.add_argument("--inward", action="store_true")
    mode.add_argument("--lobule-profile-fit", action="store_true")
    mode.add_argument("--arch-strong", action="store_true")
    mode.add_argument("--relax-rear", action="store_true")
    mode.add_argument("--lower-concha", action="store_true")
    mode.add_argument("--concha-sigma", type=float)
    mode.add_argument("--shallow-root", action="store_true")
    mode.add_argument("--concha-root", action="store_true")
    mode.add_argument("--front-groove", action="store_true")
    mode.add_argument("--front-outline", action="store_true")
    mode.add_argument("--front-rim", action="store_true")
    mode.add_argument("--arch", action="store_true")
    mode.add_argument("--fair-upper", action="store_true")
    mode.add_argument("--fair-volume", action="store_true")
    mode.add_argument("--fair", action="store_true")
    mode.add_argument("--lobule", action="store_true")
    mode.add_argument("--ridge", action="store_true")
    mode.add_argument("--interior", action="store_true")
    mode.add_argument("--upper", action="store_true")
    mode.add_argument("--bowl", action="store_true")
    mode.add_argument("--tragus", action="store_true")
    mode.add_argument("--protect-peak", action="store_true")
    run(**vars(parser.parse_args()))
