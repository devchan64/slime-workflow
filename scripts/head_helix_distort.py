"""r27.1 원화 좌표에 두상 측면 외곽과 이륜 외곽을 차례로 정합하는 검수 및 편집 좌표 변환."""

import argparse
import json
from pathlib import Path

import numpy as np
from scipy.ndimage import (
    binary_fill_holes,
    gaussian_filter1d,
    map_coordinates,
    median_filter,
)

from scripts import head_helix as helix
from scripts import head_mapped_ear as ear
from scripts import head_rim_sweep as rim
from scripts import head_side_contours as side

SLOT = ear.review.SIDE
MAP_FILE = "inverse.npz"


def boundaries(row):
    return np.flatnonzero(np.diff(np.pad(row.astype(int), 1))) - 0.5


# r27.1 정면 높이에 맞춘 414px 측면에서 뒤통수만 왼쪽 경계를 쓴다.
PROFILE_LINES = {
    "forehead": (99, 189, -1),
    "occiput": (80, 251, 0),
    "jaw": (307, 346, -1),
    "nose": (201, 267, -1),
    "philtrum": (267, 280, -1),
}
HELIX = "helix"
EDGE_MAE = "edgePeakInnerMaePx"


def line_errors(reference, model, target, actual):
    """같은 높이에서 측정한 외곽 편차와 이륜의 방사상 편차를 픽셀로 기록한다."""
    errors = {}
    for name, (start, stop, index) in PROFILE_LINES.items():
        delta = []
        for row in range(start, stop):
            a, b = boundaries(reference[row]), boundaries(model[row])
            if not len(a) or not len(b):
                raise ValueError("측면 기준선이 누락됐습니다.")
            delta.append(abs(a[index] - b[index]))
        errors[name] = float(np.mean(delta))
    errors[HELIX] = helix.compare(target, actual)[EDGE_MAE][0]
    return errors


def facial_anchors(mask):
    """코끝 최대 돌출과 인중 후퇴의 높이를 순서대로 찾는다."""

    def extreme(start, stop, choose):
        values = [boundaries(row) for row in mask[start:stop]]
        if any(not len(row) for row in values):
            raise ValueError("코와 인중의 측면 경계를 확인하세요.")
        edge = np.array([row[-1] for row in values])
        return start + int(np.median(np.flatnonzero(edge == choose(edge))))

    return [extreme(230, 262, np.max), extreme(266, 280, np.min)]


def head_map(reference, model, *, facial=False):
    """턱과 목이 분리된 행의 빈 구간까지 개별 대응한다."""

    def rows(mask):
        return np.flatnonzero(mask.any(1))

    dest, src = rows(reference), rows(model)
    if not len(dest) or not len(src) or reference.shape != model.shape:
        raise ValueError("측면 실루엣을 확인하세요.")

    def anchors(mask, indices):
        split = [i for i in indices if len(boundaries(mask[i])) == 4]
        return [indices[0], *([split[0], split[-1]] if split else []), indices[-1]]

    a, b = anchors(reference, dest), anchors(model, src)
    if len(a) != len(b):
        raise ValueError("턱과 목 경계의 대응을 확인하세요.")
    if facial:
        a[1:1] = facial_anchors(reference)
        b[1:1] = facial_anchors(model)
        if min(np.diff(a).min(), np.diff(b).min()) <= 0:
            raise ValueError("측면 기준선 순서를 확인하세요.")
    y, x = np.indices(reference.shape, dtype=float)
    ys = np.interp(y, a, b)
    ys += np.minimum(y - a[0], 0) + np.maximum(y - a[-1], 0)
    xs = x.copy()
    for j in dest:
        start = boundaries(reference[j])
        end = boundaries(model[round(ys[j, 0])])
        if len(end) != len(start) or not len(start):
            raise ValueError("단면 경계 수가 다릅니다.")
        xs[j] = np.interp(
            x[j], [-1, *start, reference.shape[1]], [-1, *end, reference.shape[1]]
        )
    return np.stack([ys, xs])


def pull(field, mask, coords):
    """가림 경계에서 배경 깊이가 섞이지 않도록 유효 표본의 가중치로 나눈다."""
    weights = map_coordinates(mask.astype(float), coords, order=1)
    value = map_coordinates(np.where(mask, field, 0.0), coords, order=1)
    return np.divide(
        value, weights, out=np.zeros_like(value), where=weights > 0
    ), weights >= 0.5


def helix_map(shape, target, source):
    """외곽의 반경 차이만 사용한다. 안쪽 골과 능선은 정합 제약에서 제외한다."""
    y, x = np.indices(shape, dtype=float)
    cx, cy = helix.CENTER
    radius = np.hypot(cx - x, (cy - y) / helix.ASPECT)
    angle = np.degrees(np.arctan2((cy - y) / helix.ASPECT, cx - x))
    smooth = ear.fresh.head.smooth
    difference = gaussian_filter1d(median_filter(source - target, 7), 3)
    shift = np.interp(angle, helix.ANGLES, difference)
    shift *= (
        smooth((angle + 78) / 18)
        * smooth((178 - angle) / 18)
        * smooth((radius - 5) / 22)
        * smooth((65 - radius) / 22)
    )
    scale = shift / np.maximum(radius, 1)
    return np.stack([y + (y - cy) * scale, x + (x - cx) * scale])


def align(reference, mask, depth, visible, *, facial=False):
    head = head_map(
        mask, binary_fill_holes(visible) if facial else visible, facial=facial
    )
    base, valid = pull(depth, visible, head)
    target = helix.trace(reference, mask)
    first = helix.trace(base, valid)
    local = helix_map(mask.shape, target[:, 0], first[:, 0])
    yy, yx = np.gradient(local[0])
    xy, xx = np.gradient(local[1])
    jac = yy * xx - yx * xy
    if jac.min() <= 0:
        raise ValueError("이륜 정합이 뒤집혔습니다.")
    coords = np.stack([map_coordinates(axis, local, order=1) for axis in head])
    final, valid = pull(depth, visible, coords)
    last = helix.trace(final, valid)
    stats = {
        "beforeIoU": float((mask & visible).sum() / (mask | visible).sum()),
        "afterIoU": float((mask & valid).sum() / (mask | valid).sum()),
        "minJacobian": float(jac.min()),
        "headOnly": helix.compare(target, first),
        "both": helix.compare(target, last),
    }
    if facial:
        stats["rawLinesPx"] = line_errors(
            mask, visible, target, helix.trace(depth, visible)
        )
        stats["mappedLinesPx"] = line_errors(mask, valid, target, last)
    return final, valid, coords, stats


# r27.1의 414px 정합 화면 전용 허용치다.
MAX_EDGE_MAE_PX = 1.0
EDIT_REGION = np.s_[175:267, 124:207]


def project_residual(values, valid, coords):
    """원화 좌표의 잔차만 메시 화면에 분배한다. 실루엣 이동량은 더하지 않는다."""
    h, w = valid.shape
    y, x = coords[:, valid]
    iy, ix = np.floor(y).astype(int), np.floor(x).astype(int)
    weights = np.zeros((h, w))
    total = np.zeros_like(weights)
    samples = values[valid]
    for j in (iy, iy + 1):
        for i in (ix, ix + 1):
            inside = (j >= 0) & (j < h) & (i >= 0) & (i < w)
            weight = ((1 - abs(y - j)) * (1 - abs(x - i)))[inside]
            indices = (j[inside], i[inside])
            np.add.at(weights, indices, weight)
            np.add.at(total, indices, weight * samples[inside])
    return np.divide(
        total, weights, out=np.zeros_like(total), where=weights > 0
    ), weights


def inward_residual(reference, baseline, aligned, valid):
    """정합된 등록본 척도에서 과도한 돌출만 낮추고 최대 이동을 6mm로 제한한다."""
    target, _, current = side.normalize([reference, baseline, aligned], valid)
    span = np.ptp(np.percentile(baseline[valid], [2, 98]))
    return np.minimum(0, 6 * np.tanh((target - current) * span / 9))


TRAGUS_ROWS = np.arange(221, 242)
TRAGUS_COLUMNS = slice(171, 192)


def tragus_edge(field, valid):
    """측면 정합 후 이개강에서 얼굴 쪽으로 상승하는 경계만 추적한다."""
    sample = field[TRAGUS_ROWS, TRAGUS_COLUMNS]
    if not valid[TRAGUS_ROWS, TRAGUS_COLUMNS].all() or not np.isfinite(sample).all():
        raise ValueError("이주 단면의 깊이가 누락됐습니다.")
    slope = np.diff(sample, axis=1)
    if np.any(slope.max(1) <= 0):
        raise ValueError("이주 경계를 확인할 수 없습니다.")
    return slope.argmax(1) + TRAGUS_COLUMNS.start + 0.5


def tragus_residual(reference, baseline, aligned, valid, *, bowl=False):
    """이주 경계 대응을 확인한 뒤 이개강 쪽 돌출부만 낮춘다."""
    target = tragus_edge(reference, valid)
    current = tragus_edge(aligned, valid)
    if np.max(abs(target - current)) > 2:
        raise ValueError("이주 경계가 정합되지 않았습니다.")
    ref, _, mesh = side.normalize([reference, baseline, aligned], valid)
    span = np.ptp(np.percentile(baseline[valid], [2, 98]))
    y, x = np.indices(valid.shape)
    offset = x - np.interp(y, TRAGUS_ROWS, gaussian_filter1d(target, 1.2))
    smooth = ear.fresh.head.smooth
    if bowl:
        # 홈 바닥을 채우지 않고 이개강 뒤쪽의 과다 돌출만 완화한다.
        weight = np.exp(-0.5 * ((offset + 12) / 7) ** 2)
        weight *= smooth((y - 217) / 7) * smooth((237 - y) / 6)
        return -1.5 * weight * smooth((mesh - ref) * span / 3)
    weight = (
        np.exp(-0.5 * ((offset + 4.8) / 4.8) ** 2)
        * smooth((y - 218) / 7)
        * smooth((245 - y) / 8)
    )
    return -4 * weight * smooth((mesh - ref) * span / 2)


def radial_shift(radius, angle, source, target):
    """골·능선·외곽의 순서를 보존하면서 각 구간의 반경을 선형 보간한다."""

    def lines(trace):
        if not np.isfinite(trace).all() or np.any(np.diff(trace, axis=1) >= 0):
            raise ValueError("이륜 단면의 구조선 순서를 확인하세요.")
        return [
            np.interp(angle, helix.ANGLES, gaussian_filter1d(column, 6))
            for column in trace.T
        ]

    edge, peak, inner = lines(source)
    end, crest, groove = lines(target)
    rise = np.clip((radius - inner) / (peak - inner), 0, 1)
    fall = np.clip((radius - peak) / (edge - peak), 0, 1)
    return (
        (1 - rise) * (groove - inner)
        + (rise - fall) * (crest - peak)
        + fall * (end - edge)
    )


LOBULE_X = np.arange(153, 190)
LOBULE_Y = np.arange(244, 277)


def lobule_edge(field, mask):
    """r27.1의 귓불 하단에서 수직 단면별 최대 하강점을 찾는다."""
    from scipy.ndimage import gaussian_filter

    zone = np.s_[240:281, 149:194]
    if not mask[zone].all() or not np.isfinite(field[zone]).all():
        raise ValueError("귓불 단면에 깊이가 누락됐습니다.")
    samples = gaussian_filter(field.astype(float), 1)[np.ix_(LOBULE_Y, LOBULE_X)]
    slope = np.diff(samples, axis=0)
    index = slope.argmin(0)
    if np.any(slope.min(0) >= 0) or np.any((index == 0) | (index == len(slope) - 1)):
        raise ValueError("귓불 하단 경계를 확인할 수 없습니다.")
    return LOBULE_Y[index] + 0.5


def lobule_profile(reference, registered, baseline, valid):
    """귓불 경계를 맞춘 뒤 가림 경계 바깥 깊이가 섞이지 않도록 안쪽에서 감쇠한다."""
    target = lobule_edge(reference, valid)
    current = lobule_edge(registered, valid)
    gap = target - current
    if np.mean(abs(gap)) > 2 or np.max(abs(gap)) > 5:
        raise ValueError("귓불 하단을 먼저 정합하세요.")
    ref, _, mesh = side.normalize([reference, baseline, registered], valid)
    span = np.ptp(np.percentile(baseline[valid], [2, 98]))
    y, x = np.indices(valid.shape)
    offset = np.interp(x, LOBULE_X, gaussian_filter1d(gap, 2))
    difference = (map_coordinates(ref, [y + offset, x], order=1) - mesh) * span
    height = np.interp(x, LOBULE_X, current) - y
    smooth = ear.fresh.head.smooth
    weight = (
        smooth((x - 139) / 16)
        * smooth((193 - x) / 15)
        * smooth((y - 234) / 12)
        * smooth(height / 4)
    )
    return weight * np.clip(difference, -3, 3)


def move_lobule(part, aligned, reference, mask, front_mask):
    """두상과 이륜을 정합한 뒤 정면 양쪽 공통 영역 안에서 귓불 하단만 이동한다."""
    from scipy.ndimage import distance_transform_edt

    points, faces = part
    depth, visible = ear.render(points, faces, aligned, SLOT)
    registered, valid, coords, stats = align(reference, mask, depth, visible)
    if (
        not np.array_equal(valid, mask)
        or stats["both"]["edgePeakInnerMaePx"][0] > MAX_EDGE_MAE_PX
    ):
        raise ValueError("귓불 편집 전 이륜 외곽을 정합하세요.")
    gap = lobule_edge(reference, mask) - lobule_edge(registered, valid)
    stats["lobuleEdgeMaePx"] = float(abs(gap).mean())
    yy, xx = np.indices(mask.shape)
    smooth = ear.fresh.head.smooth
    field = (
        np.interp(xx, LOBULE_X, gaussian_filter1d(gap, 2))
        * smooth((xx - 137) / 16)
        * smooth((196 - xx) / 10)
        * smooth((yy - 233) / 16)
        * smooth((277 - yy) / 10)
    )
    residual, weights = project_residual(field, valid, coords)
    if np.any(weights[233:277, 137:196] <= 0):
        raise ValueError("귓불 대응점이 부족합니다.")
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    origin, axes = ear.review.camera(SLOT, aligned)
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    move = 1.25 * map_coordinates(residual, [y, x], order=1) * smooth((z - 53) / 14)
    center, camera = ear.review.camera(ear.review.FRONT, aligned)
    fx, fy, _ = (mirror * 1000 @ camera.T + center).T
    clearance = map_coordinates(
        distance_transform_edt(front_mask & front_mask[:, ::-1]), [fy, fx], order=1
    )
    move *= np.tanh(np.maximum(0, clearance - 1.5) / np.maximum(3, abs(move)))
    result = points.copy()
    result[:, 1] += move * 0.001 / axes[1, 1]
    return (result, faces), stats


def move_ridge(part, aligned, reference, mask):
    """두상 정합 좌표에서 세 구조선을 이동한다. 좌우 돌출 높이는 유지한다."""
    from scipy.ndimage import distance_transform_edt

    points, faces = part
    depth, visible = ear.render(points, faces, aligned, SLOT)
    _, valid, _, stats = align(reference, mask, depth, visible)
    if (
        not np.array_equal(mask, valid)
        or stats["both"]["edgePeakInnerMaePx"][0] > MAX_EDGE_MAE_PX
    ):
        raise ValueError("이륜 외곽 정합을 확인하세요.")
    head = head_map(mask, visible)
    current = helix.trace(*pull(depth, visible, head))
    y, x = np.indices(mask.shape)
    cx, cy = helix.CENTER
    radius = np.hypot(cx - x, (cy - y) / helix.ASPECT)
    angle = np.degrees(np.arctan2((cy - y) / helix.ASPECT, cx - x))
    shift = radial_shift(radius, angle, current, helix.trace(reference, mask))
    smooth = ear.fresh.head.smooth
    shift *= (
        smooth((angle + 68) / 24)
        * smooth((158 - angle) / 25)
        * smooth((radius - 11) / 10)
        * smooth((48 - radius) / 12)
    )
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    center, axes = ear.review.camera(SLOT, aligned)
    sx, sy, z = (mirror * 1000 @ axes.T + center).T
    front = ear.review.FRONT
    origin, camera = ear.review.camera(front, aligned)
    fx, fy, _ = (mirror * 1000 @ camera.T + origin).T
    silhouette = ear.fresh.render([part], aligned, front) > 0
    clearance = map_coordinates(
        distance_transform_edt(silhouette & silhouette[:, ::-1]), [fy, fx], order=1
    )
    result = points.copy()
    theta = np.radians(angle)
    for axis, unit in enumerate((np.cos(theta), helix.ASPECT * np.sin(theta))):
        field, support = project_residual(-shift * unit, valid, head)
        if np.any(support[150:270, 110:210] <= 0):
            raise ValueError("이륜 구조선의 대응점이 부족합니다.")
        delta = map_coordinates(field, [sy, sx], order=1) * smooth((z - 59) / 13)
        if axis == 1:
            delta *= smooth((clearance - 1.5) / 5)
        result[:, 2 - axis] += delta * 0.001 / axes[axis, 2 - axis]
    return (result, faces), stats


def upper_rim_weight(shape, target):
    """정합된 원화의 이륜 능선에서 바깥 경계까지 변위를 감쇠한다."""
    y, x = np.indices(shape)
    cx, cy = helix.CENTER
    radius = np.hypot(cx - x, (cy - y) / helix.ASPECT)
    angle = np.degrees(np.arctan2((cy - y) / helix.ASPECT, cx - x))
    edge, peak, inner = [
        np.interp(angle, helix.ANGLES, gaussian_filter1d(line, 3)) for line in target.T
    ]
    width = edge - peak
    active = (angle > 30) & (angle < 159)
    if np.any(width[active] < 1) or not np.isfinite(target).all():
        raise ValueError("이륜 상단 능선과 외곽이 구분되지 않습니다.")
    smooth = ear.fresh.head.smooth
    return (
        smooth((angle - 30) / 40)
        * smooth((159 - angle) / 25)
        * smooth((edge - radius) / np.maximum(width, 1))
        * smooth((radius - inner + 8) / 8)
    )


def interior_weight(reference, aligned, valid, expected, measured):
    """이주와 이륜 안쪽 골이 정합된 단면에서만 내부 변위를 허용한다."""
    target = tragus_edge(reference, valid)
    if np.max(abs(target - tragus_edge(aligned, valid))) > 2:
        raise ValueError("이주 경계가 정합되지 않았습니다.")
    if not np.isfinite(measured).all() or not np.isfinite(expected).all():
        raise ValueError("이륜 안쪽 골의 대응이 누락됐습니다.")
    if np.mean(abs(expected[:, 2] - measured[:, 2])) > 1:
        raise ValueError("이륜 안쪽 골을 먼저 정합하세요.")
    y, x = np.indices(valid.shape)
    cx, cy = helix.CENTER
    radius = np.hypot(cx - x, (cy - y) / helix.ASPECT)
    angle = np.degrees(np.arctan2((cy - y) / helix.ASPECT, cx - x))
    groove = np.interp(angle, helix.ANGLES, expected[:, 2])
    boundary = np.interp(y, TRAGUS_ROWS, gaussian_filter1d(target, 1.2))
    smooth = ear.fresh.head.smooth
    return smooth((groove - radius) / 7) * smooth((boundary - x) / 7)


def edit_residual(
    reference,
    mask,
    depth,
    visible,
    *,
    baseline=None,
    tragus=False,
    bowl=False,
    upper=False,
    interior=False,
    lobule_profile_fit=False,
):
    """현재 메시에서 두 단계 정합을 다시 수행한다. 정합이 불완전하면 변위를 반환하지 않는다."""
    from scripts.head_fold_review import profile_target

    aligned, valid, coords, stats = align(reference, mask, depth, visible)
    if not np.array_equal(mask, valid):
        raise ValueError("측면 실루엣이 일치하지 않아 깊이 편집을 중단합니다.")
    yy, yx = np.gradient(coords[0])
    xy, xx = np.gradient(coords[1])
    region = np.s_[156:218, 118:211] if upper else EDIT_REGION
    if lobule_profile_fit:
        region = np.s_[230:278, 135:198]
    jacobian = (yy * xx - yx * xy)[region]
    if not np.isfinite(jacobian).all() or jacobian.min() <= 0:
        raise ValueError("편집 범위의 합성 좌표가 뒤집혔습니다.")
    expected = helix.trace(reference, mask)
    measured = helix.trace(aligned, valid)
    scale = np.hypot(
        np.cos(np.radians(helix.ANGLES)),
        helix.ASPECT * np.sin(np.radians(helix.ANGLES)),
    )
    error = abs(expected[:, 0] - measured[:, 0]) * scale
    if error.mean() > MAX_EDGE_MAE_PX:
        raise ValueError("이륜 외곽 오차가 커서 깊이 편집을 중단합니다.")
    residual = profile_target(aligned, reference, valid) - aligned
    if baseline is not None:
        registered, support, _, _ = align(reference, mask, *baseline)
        if not np.array_equal(mask, support):
            raise ValueError("등록본의 실루엣 정합을 확인하세요.")
        if lobule_profile_fit:
            residual = lobule_profile(reference, aligned, registered, valid)
        elif interior:
            weight = interior_weight(reference, aligned, valid, expected, measured)
            ref, _, model = side.normalize([reference, registered, aligned], valid)
            span = np.ptp(np.percentile(registered[valid], [2, 98]))
            residual = weight * 4 * np.tanh((ref - model) * span / 5)
        elif upper:
            ref, _, model = side.normalize([reference, registered, aligned], valid)
            span = np.ptp(np.percentile(registered[valid], [2, 98]))
            residual = (
                upper_rim_weight(mask.shape, expected)
                * 6
                * np.tanh((ref - model) * span / 6)
            )
        elif tragus or bowl:
            residual = tragus_residual(reference, registered, aligned, valid, bowl=bowl)
        else:
            residual = inward_residual(reference, registered, aligned, valid)
    elif tragus or bowl or upper or interior or lobule_profile_fit:
        raise ValueError("국소 보정에 등록본 깊이가 필요합니다.")
    projected, weights = project_residual(residual, valid, coords)
    if not np.isfinite(projected).all() or np.any(weights[region] <= 0):
        raise ValueError("편집 영역의 깊이 대응점이 부족합니다.")
    stats.update(
        minEditJacobian=float(jacobian.min()), edgeP95Px=float(np.percentile(error, 95))
    )
    return projected, stats


def section_coordinates(line):
    """구조선의 호 길이 1px마다 법선 방향으로 양쪽 7px를 표본화한다."""
    points = np.asarray(line, dtype=float)
    arc = np.r_[0, np.linalg.norm(np.diff(points, axis=0), axis=1).cumsum()]
    if not np.isfinite(points).all() or arc[-1] < 3 or np.any(np.diff(arc) <= 0):
        raise ValueError("구조선의 길이와 중복점을 확인하세요.")
    centers = gaussian_filter1d(
        np.array([np.interp(np.arange(arc[-1]), arc, c) for c in points.T]), 3, axis=1
    )
    normals = np.gradient(centers, axis=1)[::-1].copy()
    normals[1] *= -1
    length = np.linalg.norm(normals, axis=0)
    if np.any(length < 1e-8):
        raise ValueError("구조선의 법선 방향이 불명확합니다.")
    offsets = np.arange(-7, 7.1, 0.25)
    return (centers[:, :, None] + (normals / length)[:, :, None] * offsets)[
        ::-1
    ], offsets


def interior_peaks(profiles, offsets):
    """단면 양 끝과 오목한 부분을 배제하고 대응 불가 표본은 결측으로 남긴다."""
    middle = profiles[:, 1:-1]
    peaks = (middle > profiles[:, :-2]) & (middle >= profiles[:, 2:]) & (middle > 0)
    found = peaks.any(1) & np.isfinite(profiles).all(1)
    index = np.where(peaks, middle, -np.inf).argmax(1) + 1
    return np.where(found, offsets[index], np.nan)


def section_errors(target, relief, common):
    """위치 오차와 실제 대응된 단면 수를 함께 반환한다."""
    result = {}
    for name, line in ear.SIDE_ZONES.items():
        coords, offsets = section_coordinates(line)
        valid = map_coordinates(common.astype(float), coords, order=1).min(1) > 0.999
        peaks = [
            interior_peaks(map_coordinates(field, coords, order=1), offsets)
            for field in (target, relief)
        ]
        errors = abs(peaks[0] - peaks[1])
        matched = errors[valid & np.isfinite(errors)]
        result[name] = {
            "total": len(errors),
            "matched": len(matched),
            "meanPx": float(matched.mean()) if matched.size else None,
            "p95Px": float(np.percentile(matched, 95)) if matched.size else None,
        }
    return result


def relief_stages(reference, mask, samples, *, facial=False):
    """등록본의 정합 깊이와 공통 마스크를 고정해 단계별 굴곡 오차를 비교한다."""
    if len(samples) < 2:
        raise ValueError("등록본과 비교 후보가 필요합니다.")
    common = mask.copy()
    stages = []
    for depth, visible, registered, valid in samples:
        if not facial and not np.array_equal(valid, mask):
            raise ValueError("정합 마스크가 완전하지 않습니다.")
        head, support = pull(
            depth,
            visible,
            head_map(
                mask, binary_fill_holes(visible) if facial else visible, facial=facial
            ),
        )
        if (not facial and not np.array_equal(support, mask)) or not np.isfinite(
            depth[visible]
        ).all():
            raise ValueError("측면 깊이의 대응을 확인하세요.")
        common &= visible & support & valid
        stages.append((depth, head, registered))
    if facial:
        if common.sum() < 0.95 * mask.sum():
            raise ValueError("측면 공통 깊이 영역을 확인하세요.")
        mask = common
    anchor = samples[0][2]
    if not np.isfinite(reference[mask]).all() or any(
        not np.isfinite(field[mask]).all() for row in stages for field in row[1:]
    ):
        raise ValueError("굴곡 비교에 필요한 깊이가 누락됐습니다.")

    # 척도는 전체 정합 두상에서 한 번만 구한다. 단계별 가림은 각 필터와 최종 표본에만 적용한다.
    normalized = side.normalize([reference, anchor, anchor], mask)[0]
    span = np.ptp(np.percentile(anchor[mask], [2, 98]))
    target = ear.review.relief(normalized * span, mask)
    inner = ear.binary_erosion(common, iterations=2)

    results = []
    for (raw, head, both), sample in zip(stages, samples, strict=True):
        fields = {
            "raw": (raw, sample[1]),
            "headOnly": (head, mask),
            "both": (both, mask),
        }
        scores = {}
        profiles = {}
        for stage, (field, support) in fields.items():
            relief = ear.review.relief(field, support)
            deviations = ear.zone_deviations(target, (relief,), inner)
            scores[stage] = {name: values[0] for name, values in deviations.items()}
            profiles[stage] = section_errors(target, relief, common)
        results.append({**scores, "sectionPeaks": profiles})
    return {
        "commonPixels": int(common.sum()),
        "anchorSpanMm": float(span),
        "samples": results,
    }


def run(root, source, candidate, out, previous=None):
    views, archive, _ = ear.inputs(root, source)
    aligned = ear.cut.aligned_views(views)
    trial = ear.review.trial
    with (
        np.load(archive) as data,
        np.load(root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE) as raw,
    ):
        ref = data[f"{ear.DEPTH_KEY}{SLOT}"]
        mask = data[f"{ear.cut.MASK_KEY}{SLOT}"]
        _, _, xkey, ykey = ear.mapping.MAPPING_FIELDS
        coords = [data[f"{key}{SLOT}"] for key in (ykey, xkey)]
        rgb = np.stack(
            [
                map_coordinates(channel, coords, order=1)
                for channel in raw[trial.RGB][SLOT, :, :, :3].transpose(2, 0, 1)
            ],
            axis=-1,
        )
    fields = [ref]
    common = mask.copy()
    maps = []
    reports = []
    samples = []
    for path in (source, candidate):
        depth, visible = ear.render(*rim.read_skin(path), aligned, SLOT)
        result, valid, inverse, stats = align(ref, mask, depth, visible, facial=True)
        samples.append((depth, visible, result, valid))
        common &= valid
        fields.append(result)
        maps.append(inverse)
        reports.append(stats)
    paths = [source, candidate]
    if previous is not None:
        depth, visible = ear.render(*rim.read_skin(previous), aligned, SLOT)
        result, valid, _, _ = align(ref, mask, depth, visible, facial=True)
        samples.append((depth, visible, result, valid))
        paths.append(previous)
    relief = relief_stages(ref, mask, samples, facial=True)
    for item, path in zip(relief["samples"], paths, strict=True):
        item["model"] = path.name
    normalized = side.normalize(fields, common)
    rgb[~common] = side.DARK
    out.mkdir(exist_ok=False)
    np.savez_compressed(out / MAP_FILE, coordinates=maps, common=common)
    for detail, name in ((True, "detail.png"), (False, "full.png")):
        side.draw(normalized, common, rgb, detail).save(out / name)
    (out / side.REPORT).write_text(
        json.dumps(
            {
                "registration": reports,
                "distances": side.distances(normalized, common),
                "fixedReliefMm": relief,
            },
            indent=2,
            allow_nan=False,
        )
    )
    print(reports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "candidate", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--previous", type=Path)
    run(**vars(parser.parse_args()))
