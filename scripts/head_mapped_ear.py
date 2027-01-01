"""고정 매핑에서 가시 귀의 상대 깊이 잔차를 계산해 좌우 대칭으로 조형한다."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import (
    binary_erosion,
    distance_transform_edt,
    gaussian_filter,
    gaussian_filter1d,
    map_coordinates,
)
from scipy.spatial import cKDTree

from scripts import ear_rear_levels as levels
from scripts import ear_rear_refine as refine
from scripts import head_front_cut as cut
from scripts.head_front_cut import (
    fresh,
    geometry,
    mapping,
    review,
    stage,
    surface,
    topology,
)

DETAIL = "ear-mapped.png"
SECTION_CHART = "concha-sections.png"
MAPPING_HASH = "mappingHash"
DEPTH_KEY = "depth"
SILHOUETTE_DIFF = "silhouetteChangedPixels"
VIEWS_HASH = "viewsHash"
SLOTS = (review.FRONT, review.REAR, review.SIDE)
WINDOW = np.s_[156:280, 110:210]
# r27.1 측면 원화를 정면 높이에 맞춘 414px 좌표에서 지정한 검수 범위다.
SIDE_ZONES = {
    "helix": [
        (139, 207),
        (139, 193),
        (148, 182),
        (158, 179),
        (174, 183),
        (182, 196),
        (181, 210),
        (169, 225),
    ],
    "antihelix": [
        (157, 239),
        (151, 230),
        (151, 219),
        (157, 211),
        (169, 205),
        (175, 205),
    ],
    "concha": [(174, 215), (163, 224), (164, 233), (176, 238)],
    "tragus": [(184, 218), (184, 231)],
    "lobule": [(166, 249), (178, 255), (185, 255)],
}
ZONE_ERRORS = "sideReliefErrors"


def check_zones(errors):
    """한 부위의 악화도 다른 부위의 개선으로 상쇄하지 않는다."""
    if set(errors) != set(SIDE_ZONES):
        raise ValueError("귀 구조별 측정 누락")
    for name, (before, after) in errors.items():
        if not np.isfinite([before, after]).all() or after > before:
            raise ValueError(f"{name} 높이 오차 확인 필요")


def side_errors(fields, common):
    """편집 전 메시의 높이 단위로 환산해 각 구조선 주변 3px의 평균 절대 편차를 비교한다."""
    if common.shape != (414, 414):
        raise ValueError("측면 구조선의 좌표계가 다릅니다.")
    inner = binary_erosion(common, iterations=2)
    reference, before, after = [review.relief(field, common) for field in fields]
    scale = np.std(reference[inner])
    baseline = np.std(before[inner])
    if not np.isfinite([scale, baseline]).all() or min(scale, baseline) <= 1e-10:
        raise ValueError("귀 높이의 변화가 부족합니다.")
    target = reference * baseline / scale
    return zone_deviations(target, (before, after), inner)


def zone_deviations(target, fields, inner):
    """미리 환산한 굴곡을 같은 구조선 띠에서 표본별로 측정한다."""
    result = {}
    for name, line in SIDE_ZONES.items():
        band = Image.new("L", (414, 414))
        ImageDraw.Draw(band).line(line, fill=1, width=7, joint="curve")
        selection = inner & np.asarray(band, dtype=bool)
        if selection.sum() < 20:
            raise ValueError(f"{name}의 유효 깊이 부족")
        result[name] = [
            float(np.mean(np.abs((target - field)[selection])))
            for field in fields
        ]
    return result


def inputs(root, source):
    """r27.1 전용 구조선 좌표가 다른 두상에 적용되는 것을 막는다."""
    reference = root / review.trial.INPUTS / fresh.REFERENCE
    if hashlib.sha256(reference.read_bytes()).hexdigest() != fresh.head.REFERENCE_HASH:
        raise ValueError("마네킨 r27.1 전용 실험 좌표입니다.")
    archive = source / mapping.ARCHIVE
    cameras = root / review.trial.INPUTS / review.trial.VIEWS
    stats = json.loads((source / stage.METRICS).read_text())
    for path, key in ((archive, MAPPING_HASH), (cameras, VIEWS_HASH)):
        if hashlib.sha256(path.read_bytes()).hexdigest() != stats[key]:
            raise ValueError("매핑 또는 카메라 변경")
    mapping.validate_mapping(root, archive)
    return json.loads(cameras.read_text()), archive, stats


def region(slot, mask):
    y, x = np.indices(mask.shape)
    if slot == review.SIDE:
        h, l, r = review.ANCHORS.T
        rows = np.linspace(171, 268, len(np.arange(h.min(), h.max() + 1)))
        sy = np.interp(y, rows, np.arange(h.min(), h.max() + 1))
        return (
            (x > np.interp(sy, h, l) + 2)
            & (x < np.interp(sy, h, r) - 2)
            & (y > 173)
            & (y < 266)
        )
    return (
        mask
        & (y > 173)
        & (y < 266)
        & (x < np.interp(y, [173, 205, 245, 266], [86, 95, 103, 109]))
    )


def render(p, f, views, slot):
    depth, mask = review.projected(p * 1000, f, views, slot, (414, 414))
    if slot == review.REAR:
        return depth[:, ::-1], mask[:, ::-1]
    return depth, mask


def compare(ref, depth, common):
    inner = binary_erosion(common, iterations=2)

    def errors(a, b):
        corr = float(np.corrcoef(a[inner], b[inner])[0, 1])
        distance = refine.score(levels.levels(a, inner)[1], levels.levels(b, inner)[1])
        return [distance, corr]

    return [
        errors(ref, depth),
        errors(review.relief(ref, common), review.relief(depth, common)),
    ]


def structure_gradient(delta, inner, area):
    """정규화 가우시안 차분의 역전파로 구조선 주변의 높이 오차를 줄인다."""
    weights = np.zeros_like(delta)
    for line in SIDE_ZONES.values():
        band = Image.new("L", (414, 414))
        ImageDraw.Draw(band).line(line, fill=1, width=7, joint="curve")
        selection = inner & np.asarray(band, dtype=bool)
        weights[selection] += 1
    residual = weights * np.sign(delta)

    def gradient(sigma):
        density = gaussian_filter(area.astype(float), sigma)
        return gaussian_filter(residual / np.maximum(density, 1e-9), sigma)

    delta = 6 * (gradient(1) - gradient(5))
    return gaussian_filter(np.where(area, np.clip(delta, -3.0, 3.0), 0), 1)


def move(p, f, views, ref, mask, gain, structure_fit=False):
    slot = review.SIDE
    origin, axes = review.camera(slot, views)
    actual, valid = render(p, f, views, slot)
    full = valid & mask
    area = region(slot, mask) & full
    inner = binary_erosion(area, iterations=2)
    a, b = [review.relief(field, full) for field in (ref, actual)]
    delta = a * np.std(b[inner]) / np.std(a[inner]) - b
    if structure_fit:
        field = structure_gradient(delta, inner, full)
    else:
        field = gaussian_filter(np.where(area, np.clip(delta, -3.0, 3.0), 0), 2)
    mirrored = p.copy()
    mirrored[:, 0] = -abs(p[:, 0])
    screen = mirrored * 1000 @ axes.T + origin
    coords = screen[:, 1::-1].T

    def sample(values):
        return map_coordinates(values, coords, order=1)

    shift = sample(field) * gain
    visible = sample(actual) - screen[:, 2]
    shift *= fresh.head.smooth((30 - visible) / 27)
    shift *= fresh.head.smooth((abs(p[:, 0]) * 1000 - 56) / 10)
    front_origin, front_axes = review.camera(review.FRONT, views)
    front = mirrored * 1000 @ front_axes.T + front_origin
    front_depth, front_mask = render(p, f, views, review.FRONT)
    rear_depth, _ = render(p, f, views, review.REAR)
    rear_origin, rear_axes = review.camera(review.REAR, views)
    rear = mirrored * 1000 @ rear_axes.T + rear_origin
    for depth, projection in ((front_depth, front), (rear_depth[:, ::-1], rear)):
        gap = map_coordinates(depth, projection[:, 1::-1].T, order=1) - projection[:, 2]
        shift *= fresh.head.smooth((gap - 0.5) / 6)
    edge = front_mask.argmax(1)
    distance = front[:, 0] - np.interp(front[:, 1], np.arange(len(edge)), edge)
    shift *= fresh.head.smooth((distance - 2) / 10)
    clearance = map_coordinates(
        distance_transform_edt(front_mask), front[:, 1::-1].T, order=1
    )
    shift *= fresh.head.smooth((clearance - 3) / 7)
    if structure_fit:
        shift *= fresh.head.smooth((227 - screen[:, 1]) / 12)
        for slot in (review.FRONT, review.REAR):
            o, a = review.camera(slot, views)
            index, _ = review.visible_triangle_samples(p * 1000 @ a.T + o, f)
            locked = np.zeros(len(p), bool)
            locked[f[np.unique(index[index >= 0])]] = True
            shift[locked | locked[cKDTree(p).query(p * surface.REFLECTION)[1]]] = 0
    result = p.copy()
    result[:, 0] += np.sign(p[:, 0]) * shift * 0.001
    return result


def root_weight(p):
    radial = abs(p[:, 0]) * 1000

    return fresh.head.smooth((radial - 73) / 9)


def paired_depth_shift(p, f, aligned, data):
    change = np.zeros(len(p))
    mirrored = p.copy()
    mirrored[:, 0] = -abs(p[:, 0])
    for slot, sign in [(review.FRONT, 1), (review.REAR, -1)]:
        d, m = render(p, f, aligned, slot)
        o, a = review.camera(slot, aligned)
        u, v, t = (mirrored * 1000 @ a.T + o).T
        if slot == review.REAR:
            u = d.shape[1] - 1 - u
        full = m & data[f"{cut.MASK_KEY}{slot}"]
        area = region(slot, m) & full
        inner = binary_erosion(area, iterations=2)
        ref, b = [
            review.relief(field, full) for field in (data[f"{DEPTH_KEY}{slot}"], d)
        ]
        delta = ref * np.std(b[inner]) / np.std(ref[inner]) - b
        reference_depth = data[f"{DEPTH_KEY}{slot}"]
        delta += 0.4 * (
            (reference_depth - reference_depth[inner].mean())
            * np.std(d[inner])
            / np.std(reference_depth[inner])
            - (d - d[inner].mean())
        )
        field = gaussian_filter(np.where(area, np.clip(delta, -3, 3), 0), 2)
        gap = map_coordinates(gaussian_filter(d, 2), [v, u], order=1) - t
        change += (
            sign
            * map_coordinates(field, [v, u], order=1)
            * fresh.head.smooth((10 - gap) / 9)
        )
    return change * root_weight(p)


def place_ear(p, aligned, offset_mm):
    """정면 좌표를 고정하고 측면 귀 영역의 뒤쪽 위치를 조절한다."""
    o, a = review.camera(review.SIDE, aligned)
    mirrored = p.copy()
    mirrored[:, 0] = -abs(p[:, 0])
    x, y, _ = (mirrored * 1000 @ a.T + o).T
    w = (
        root_weight(p)
        * fresh.head.smooth((y - 150) / 27)
        * fresh.head.smooth((280 - y) / 23)
        * fresh.head.smooth((210 - x) / 42)
        * fresh.head.smooth((x - 95) / 36)
    )
    q = p.copy()
    q[:, 2] -= offset_mm * w * 0.001
    return q


MIN_FACE_COSINE = 0.45


def unit_normals(points, faces):
    a, b, c = points[faces].transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    size = np.linalg.norm(normal, axis=1)
    if not np.isfinite(size).all() or np.any(size == 0):
        raise ValueError("잘못된 삼각형")
    return normal / size[:, None]


def minimum_cosine(p, q, f):
    faces = f[np.any(np.any(p != q, axis=1)[f], axis=1)]
    if not len(faces):
        return 1.0
    return float((unit_normals(p, faces) * unit_normals(q, faces)).sum(1).min())


PROFILE_ROWS = (185, 197, 205, 214, 221)
# r27.168 측면 깊이의 수평 단면에서 읽은 대이륜 위치와 원화 방향 이동량(px).
RIDGE_ERROR = "ridgeErrorPx"
RIDGE_ROWS = (180, 190, 198, 205, 210, 215, 220, 225, 230, 235, 240, 250)
RIDGE_SHIFT = (0, -1, 2, 7, 3, -1, -4, -7, -8, -5, 2, 0)
RIDGE_SECTIONS = {
    "helix": [
        (195, 124, 146),
        (200, 123, 145),
        (205, 123, 145),
        (210, 123, 145),
        (215, 124, 146),
        (220, 125, 147),
        (225, 127, 148),
        (230, 129, 149),
    ],
    "antihelix": [
        (205, 153, 173),
        (210, 151, 170),
        (215, 151, 166),
        (220, 149, 166),
        (225, 148, 166),
        (230, 149, 169),
        (235, 151, 171),
        (240, 159, 175),
    ],
}


UPPER_SECTIONS = {"upperHelix": [(x, 169, 198) for x in range(140, 181, 4)]}


def align_upper(p, f, aligned, data, controls):
    """r27.169에서 측정한 이륜 세로 편차와 대이륜 잔차를 양쪽에 같은 방향으로 반영한다."""
    gain, h, c = controls
    o, a = review.camera(review.SIDE, aligned)
    mir = p.copy()
    mir[:, 0] = -abs(mir[:, 0])
    x, y, z = (mir * 1000 @ a.T + o).T
    u, b = review.camera(review.FRONT, aligned)
    front = mir * 1000 @ b.T + u
    _, mask = render(p, f, aligned, review.FRONT)
    clearance = map_coordinates(
        distance_transform_edt(mask), front[:, 1::-1].T, order=1
    )

    offset = np.interp(
        x,
        [130, 140, 144, 150, 156, 162, 168, 176, 181, 192],
        [0, -7, -5, 1, 2, -3, 0, 7, 9, 0],
    )
    w = np.exp(-0.5 * ((y - 181) / 7) ** 2) * fresh.head.smooth((z - 63) / 13)
    q = p.copy()
    q[:, 1] += (
        gain
        * (0.35 + 0.65 * fresh.head.smooth((x - 150) / 15))
        * offset
        * w
        * fresh.head.smooth((clearance - 1.5) / 5)
        / (1000 * a[1, 1])
    )

    correction = paired_depth_shift(p, f, aligned, data)
    mid = np.interp(y, [190, 210, 220, 230, 240], [159, 157, 159, 163, 167])
    ww = np.exp(-0.5 * ((x - mid) / 9) ** 2) * fresh.head.smooth((z - 72) / 12)
    delta = np.interp(
        y,
        [195, 205, 210, 215, 220, 225, 230, 235, 240, 250],
        [0, 2, 1, 0, -1, -3, -3, -2, 1, 0],
    )

    q[:, 2] += h * delta * ww / (1000 * a[0, 2])
    q[:, 2] += (
        c
        * 0.001
        * correction
        * fresh.head.smooth((x - 157) / 12)
        * fresh.head.smooth((222 - y) / 12)
    )
    q[:, 2] += (
        0.000023
        * correction
        * fresh.head.smooth((154 - x) / 10)
        * fresh.head.smooth((210 - y) / 12)
    )

    return q


def ridge_errors(fields, common, sections_by_name=RIDGE_SECTIONS, *, samples=None):
    """고정 단면의 양의 국소 최대점 중 가장 높은 점을 찾고 누락 시 탐색 폭만큼 벌점 처리한다."""
    reliefs = [review.relief(field, common) for field in fields]
    result = {}
    for name, sections in sections_by_name.items():
        errors = []
        for y, left, right in sections:
            peaks = []
            for field in reliefs:
                row = field[y]
                ids = np.arange(left, right)
                valid = (
                    common[y, ids]
                    & (row[ids] > 0)
                    & (row[ids] > row[ids - 1])
                    & (row[ids] > row[ids + 1])
                )
                ids = ids[valid]
                peaks.append(int(ids[row[ids].argmax()]) if len(ids) else None)
            if peaks[0] is None:
                raise ValueError("원화 능선 위치 확인 필요")
            if samples is not None:
                samples.setdefault(name, []).append(
                    {"row": y, "reference": peaks[0], "positions": peaks[1:]}
                )
            errors.append(
                [
                    abs(x - peaks[0]) if x is not None else right - left
                    for x in peaks[1:]
                ]
            )
        result[name] = np.mean(errors, axis=0).tolist()
    return result


HELIX = "helix"


def helix_offsets(samples):
    """r27.174의 측면에서 누락된 능선을 이동량으로 오인하지 않도록 한다."""
    offsets = []
    for section in samples[HELIX]:
        position = section["positions"][0]
        if position is None:
            raise ValueError("이륜의 연속적인 대응점을 확인하세요.")
        offsets.append(section["reference"] - position)
    if not offsets or np.ptp(offsets) > 4 or max(map(abs, offsets)) > 8:
        raise ValueError("이륜 대응점의 편차가 커서 자동 이동을 중단합니다.")
    return float(np.median(offsets))


def limit_face_rotation(points, faces, step):
    """과도하게 회전한 삼각형의 정점만 감쇠하고 수렴하지 않으면 결과를 반환하지 않는다."""

    def normals(vertices):
        a, b, c = vertices[faces].transpose(1, 0, 2)
        return np.cross(b - a, c - a)

    original = normals(points)
    displacement = step.copy()
    for _ in range(15):
        current = normals(points + displacement)
        unsafe = (original * current).sum(1) <= 0.58 * np.linalg.norm(
            original, axis=1
        ) * np.linalg.norm(current, axis=1)
        if not unsafe.any():
            return points + displacement
        displacement[np.unique(faces[unsafe])] *= 0.6
    raise ValueError("국소 세분화의 면 방향이 안정되지 않았습니다.")


def round_pocket(points, faces, aligned, gain):
    """r27.174에서 Loop 가중치로 이개강을 세분화하고 정면·후면의 가시 삼각형은 고정한다."""
    from scipy.sparse import csr_matrix

    origin, axes = review.camera(review.SIDE, aligned)

    def coordinates(vertices):
        mirror = vertices.copy()
        mirror[:, 0] = -abs(vertices[:, 0])
        return (mirror * 1000 @ axes.T + origin).T

    x, y, z = coordinates(points)
    smooth = fresh.head.smooth
    w = (
        smooth((x - 160) / 8)
        * smooth((185 - x) / 10)
        * smooth((y - 195) / 12)
        * smooth((230 - y) / 12)
        * smooth((z - 59) / 11)
        * smooth((85 - z) / 5)
    )
    active = faces[(w[faces] > 0).any(1)]
    if not len(active):
        raise ValueError("이개강에 분할할 면이 없습니다.")
    pairs = np.stack((active, np.roll(active, 1, axis=1)), axis=2).reshape(-1, 2)
    edges = np.unique(np.sort(pairs, axis=1), axis=0)
    # 노출된 면의 중점도 GLB 저장 때 반올림되므로 그 변은 처음부터 나누지 않는다.
    blocked = np.zeros(len(faces), bool)
    for slot in (review.FRONT, review.REAR):
        o, a = review.camera(slot, aligned)
        index, _ = review.visible_triangle_samples(points * 1000 @ a.T + o, faces)
        blocked[np.unique(index[index >= 0])] = True
    mirror = cKDTree(points).query(points * surface.REFLECTION)[1]
    fixed = np.vstack((faces[blocked], mirror[faces[blocked]]))
    fixed_edges = np.sort(
        np.stack((fixed, np.roll(fixed, 1, axis=1)), axis=2).reshape(-1, 2), axis=1
    )

    def codes(pairs):
        return pairs[:, 0].astype(np.int64) * len(points) + pairs[:, 1]

    edges = edges[~np.isin(codes(edges), codes(fixed_edges))]
    if not len(edges):
        raise ValueError("이개강에 분할할 내부 변이 없습니다.")
    refined, triangles = split_patch(points, faces, edges)
    directed = (faces.ravel(), np.roll(faces, 1, axis=1).ravel())
    adjacency = csr_matrix(
        (np.ones(faces.size), directed), shape=(len(points), len(points))
    )
    old = (
        0.375
        * ((adjacency @ points) / np.asarray(adjacency.sum(axis=1)) - points)
        * w[:, None]
    )
    opposite = csr_matrix(
        (np.roll(faces, 2, axis=1).ravel() + 1, directed), shape=adjacency.shape
    )
    i, j = edges.T
    ids = (
        np.stack(
            [np.asarray(opposite[i, j]).ravel(), np.asarray(opposite[j, i]).ravel()], 1
        )
        - 1
    )
    if (ids < 0).any() or (ids >= len(points)).any():
        raise ValueError("분할 변에 대응하는 두 면이 필요합니다.")
    mid = (
        0.25
        * (points[ids].mean(1) - refined[len(points) :])
        * w[edges].mean(1)[:, None]
    )
    step = np.vstack((old, mid))
    protected = np.zeros(len(refined), bool)
    for slot in (review.FRONT, review.REAR):
        o, a = review.camera(slot, aligned)
        index, _ = review.visible_triangle_samples(refined * 1000 @ a.T + o, triangles)
        protected[triangles[np.unique(index[index >= 0])]] = True
    distance, mirror = cKDTree(refined).query(refined * surface.REFLECTION)
    if distance.max() > 1e-7:
        raise ValueError("대칭 대응점이 없습니다.")
    step[protected | protected[mirror]] = 0
    x, y, _ = coordinates(refined)
    step *= (gain * smooth((176 - x) / 6) * smooth((y - 195) / 8))[:, None]
    return refined, triangles, limit_face_rotation(refined, triangles, step)


def pocket_shift(x, y, z, adjust):
    """r27.174의 이개강 안쪽만 경사면 쪽으로 이동한다. 외측 이륜은 고정한다."""
    smooth = fresh.head.smooth
    weight = (
        smooth((x - 160) / 8)
        * smooth((185 - x) / 10)
        * smooth((y - 195) / 12)
        * smooth((230 - y) / 12)
        * smooth((z - 59) / 11)
        * smooth((85 - z) / 5)
    )
    target = 78 - 0.8 * (x - 171) + 0.7 * adjust
    return 0.36 * weight * (target - z)


def soften_concha(points, faces, aligned, data, gain, pocket=False):
    """r27.174 전체 두상의 측면 깊이와 원화 굴곡 잔차로 이개강 단차를 완화한다."""
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    origin, axes = review.camera(review.SIDE, aligned)
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    depth, mask = render(points, faces, aligned, review.SIDE)
    common = mask & data[f"{cut.MASK_KEY}{review.SIDE}"]
    reference, actual = [
        review.relief(field, common)
        for field in (data[f"{DEPTH_KEY}{review.SIDE}"], depth)
    ]
    scale = reference[common].std()
    if not np.isfinite(scale) or scale < 1e-10:
        raise ValueError("측면 원화의 유효 굴곡이 부족합니다.")
    residual = reference * actual[common].std() / scale - actual
    if pocket:
        adjust = map_coordinates(
            gaussian_filter(np.clip(residual, -3, 3), 1.8), [y, x], order=1
        )
        result = points.copy()
        result[:, 0] += (
            np.sign(points[:, 0]) * 0.001 * gain * pocket_shift(x, y, z, adjust)
        )
        return result
    result = align_outer_helix(points, faces, aligned, data, gain * 0.48, True)
    o, a = review.camera(review.FRONT, aligned)
    front = mirror * 1000 @ a.T + o
    _, visible = render(points, faces, aligned, review.FRONT)
    clearance = map_coordinates(
        distance_transform_edt(visible), front[:, 1::-1].T, order=1
    )
    target = map_coordinates(gaussian_filter(depth, 3), [y, x], order=1)
    adjust = map_coordinates(
        gaussian_filter(np.clip(residual, -3, 3), 2), [y, x], order=1
    )
    smooth = fresh.head.smooth
    weight = (
        smooth((x - 146) / 10)
        * smooth((190 - x) / 10)
        * smooth((y - 174) / 16)
        * smooth((252 - y) / 13)
        * smooth((z - 55) / 15)
        * smooth((clearance - 2) / 10)
    )
    result[:, 0] += (
        np.sign(points[:, 0])
        * 0.001
        * gain
        * weight
        * (0.22 * (target - z) + 0.25 * adjust)
    )
    return result


def visibility_jumps(first, last, left, right):
    """교차 없는 폐곡면 단면에서 각 선분 끝의 좌우 가시 깊이 극한을 비교한다."""
    start = first[:, 1:]
    delta = last[:, 1:] - start
    ends = np.concatenate((start[:, 0], last[:, 1]))
    # 짧은 선분도 보존한다. 반올림하면 양옆의 가시 표면이 끊길 수 있다.
    knots = np.unique(ends)
    knots = knots[(knots > left) & (knots < right)]
    valid = delta[:, 0] != 0
    start, delta = start[valid], delta[valid]
    end = last[valid, 1]
    lower = np.minimum(start[:, 0], end)
    upper = np.maximum(start[:, 0], end)
    jumps = []
    for x in knots:
        before = (lower < x) & (upper >= x)
        after = (lower <= x) & (upper > x)
        if not before.any() or not after.any():
            raise ValueError("단면의 가시 깊이가 비어 있습니다.")

        def nearest(mask, x):
            a, d = start[mask], delta[mask]
            return float(np.max(a[:, 1] + (x - a[:, 0]) * d[:, 1] / d[:, 0]))

        difference = nearest(after, x) - nearest(before, x)
        if abs(difference) > 1e-5:
            jumps.append({"x": float(x), "deltaMm": difference})
    return jumps


def concha_chart(parts, aligned):
    """동일 축척에서 실제 절단선, 가시 깊이, 가림 간격을 겹쳐 표시한다."""
    canvas = Image.new("RGB", (1100, 820), "#0c1621")
    origin, axes = review.camera(review.SIDE, aligned)
    for index, (points, faces) in enumerate(parts):
        screen = (points * 1000 @ axes.T + origin)[:, [1, 0, 2]]
        for panel, row in enumerate((199, 214, 230)):
            tile = Image.new("RGB", (540, 248), "#142534")
            pen = ImageDraw.Draw(tile)
            first, last = section_segments(screen, faces, row)

            def pixel(x, z):
                return (round(10 * (x - 143)), round(6.5 * (96 - z)))

            for level in (65, 70, 75, 80, 85, 90, 95):
                pen.line([pixel(143, level), pixel(197, level)], fill="#2a4054")
                pen.text(pixel(144, level), str(level), fill="#b6c6d8")
            for a, b in zip(first, last, strict=True):
                pen.line([pixel(*a[1:]), pixel(*b[1:])], fill="#91a8bd", width=2)
            columns = np.arange(146, 194, 0.1)
            depths = section_depth(screen, faces, row, columns)
            for x, z in zip(columns, depths, strict=True):
                pen.point(pixel(x, z), fill="#27ffd2")
                pen.point(pixel(x, z + 0.1), fill="#27ffd2")
            for jump in visibility_jumps(first, last, 155, 183):
                x = jump["x"]
                if abs(jump["deltaMm"]) < 0.5:
                    continue
                ends = section_depth(screen, faces, row, [x - 1e-6, x + 1e-6])
                pen.line([pixel(x, z) for z in ends], fill="#ff9858", width=2)
            pen.text((424, 8), f"row {row} px", fill="white")
            canvas.paste(tile, (6 + index * 548, 49 + panel * 256))
    pen = ImageDraw.Draw(canvas)
    pen.text((10, 8), "BEFORE", fill="white")
    pen.text((555, 8), "AFTER", fill="white")
    pen.text((10, 27), "Mesh section (depth in mm)", fill="#91a8bd")
    pen.text((200, 27), "Visible surface", fill="#27ffd2")
    pen.text((330, 27), "Occlusion jump >= 0.5 mm", fill="#ff9858")
    return canvas


def concha_steps(part, aligned):
    """r27.174의 한 픽셀 단차와 단면에서 실제로 드러나는 가림 경계를 분리한다."""
    origin, axes = review.camera(review.SIDE, aligned)
    points, faces = part
    screen = (points * 1000 @ axes.T + origin)[:, [1, 0, 2]]
    low, high = screen[faces, 0].min(1), screen[faces, 0].max(1)
    columns = np.arange(155, 184)
    depths = []
    jumps = []
    for row in range(190, 240):
        selected = faces[(low <= row) & (high > row)]
        depths.append(section_depth(screen, selected, row, columns))
        first, last = section_segments(screen, selected, row)
        for jump in visibility_jumps(first, last, columns[0], columns[-1]):
            jumps.append({"row": row, **jump})
    return {**step_summary(np.stack(depths)), "visibilityJumps": jumps}


def step_summary(depths):
    steps = abs(np.diff(depths, axis=1))
    if not steps.size or not np.isfinite(steps).all():
        raise ValueError("유효한 단면 깊이가 필요합니다.")
    return {"p95Mm": float(np.percentile(steps, 95)), "maxMm": float(steps.max())}


def spread_ridges(x, y, z, offset):
    """r27.174에서 대이륜 상부를 앞으로, 외측 이륜을 뒤로 분산한다. 단위는 측면 픽셀이다."""
    if not -8 <= offset < 0:
        raise ValueError("외측 이륜이 앞쪽으로 치우친 경우에만 간격을 넓힙니다.")
    smooth = fresh.head.smooth
    inner = np.exp(-(((x - 162) / 9) ** 2) - ((y - 205) / 8) ** 2) * smooth(
        (z - 82) / 6
    )
    outer = (
        smooth((z - 68) / 15)
        * smooth((y - 174) / 20)
        * smooth((250 - y) / 21)
        * smooth((161 - x) / 22)
    )
    return offset * outer + min(3, -offset) * inner


def align_outer_helix(points, faces, aligned, data, gain, spread=False):
    """전체 두상의 측면 등고선에서 이륜 편차를 구하고 양쪽에 같은 변위를 적용한다."""
    depth, visible = render(points, faces, aligned, review.SIDE)
    common = visible & data[f"{cut.MASK_KEY}{review.SIDE}"]
    samples = {}
    ridge_errors((data[f"{DEPTH_KEY}{review.SIDE}"], depth), common, samples=samples)
    offset = helix_offsets(samples)
    origin, axes = review.camera(review.SIDE, aligned)
    mirror = points.copy()
    mirror[:, 0] = -abs(points[:, 0])
    x, y, z = (mirror * 1000 @ axes.T + origin).T
    smooth = fresh.head.smooth
    weight = (
        smooth((z - 68) / 15)
        * smooth((y - 174) / 20)
        * smooth((250 - y) / 21)
        * smooth((161 - x) / 22)
    )
    result = points.copy()
    shift = spread_ridges(x, y, z, offset) if spread else offset * weight
    result[:, 2] += gain * shift / (1000 * axes[0, 2])
    return result


def align_ridge(p, f, aligned, data, gain):
    """대이륜의 위치를 측면 수평 방향으로 이동하고 앞쪽 접합부 깊이를 함께 조절한다."""
    origin, axes = review.camera(review.SIDE, aligned)
    mirrored = p.copy()
    mirrored[:, 0] = -abs(mirrored[:, 0])
    x, y, z = (mirrored * 1000 @ axes.T + origin).T
    delta = np.interp(y, RIDGE_ROWS, RIDGE_SHIFT)
    mid = np.interp(y, [190, 210, 220, 230, 240], [159, 157, 159, 163, 167])
    weight = np.exp(-0.5 * ((x - mid) / 9) ** 2) * fresh.head.smooth((z - 72) / 12)
    q = p.copy()
    q[:, 2] += gain * delta * weight / (1000 * axes[0, 2])
    correction = paired_depth_shift(p, f, aligned, data)
    q[:, 2] += (
        0.0004
        * correction
        * fresh.head.smooth((x - 165) / 14)
        * fresh.head.smooth((232 - y) / 15)
    )
    return q


def apply_profile(p, q, views, profile):
    origin, axes = review.camera(review.SIDE, views)
    rows = p * 1000 @ axes[1] + origin[1]
    scale = np.interp(rows, PROFILE_ROWS, profile)
    scale[rows > 222] = 0
    return p + (q - p) * scale[:, None]


def split_patch(points, faces, edges):
    """선택한 변의 중점을 인접 삼각형이 공유한다. 경계에서 원래 감김을 유지한다."""
    edges = np.unique(np.sort(edges, axis=1), axis=0)
    if not len(edges):
        return points, faces
    keys = edges[:, 0].astype(np.int64) * len(points) + edges[:, 1]
    start = faces.astype(np.int64)
    end = np.roll(start, -1, axis=1)
    codes = np.minimum(start, end) * len(points) + np.maximum(start, end)
    ids = np.searchsorted(keys, codes)
    active = keys[ids.clip(max=len(keys) - 1)] == codes
    counts = active.sum(1)
    if not np.all(np.bincount(ids[active], minlength=len(keys)) == 2):
        raise ValueError("분할 변에 인접한 두 면이 필요합니다.")
    mid = points[edges].mean(1)
    triangles = []
    for i in np.flatnonzero(counts):
        size = counts[i]
        k = int(active[i].argmax()) if size == 1 else (int(active[i].argmin()) + 1) % 3
        a, b, c = np.roll(faces[i], -k)
        x, y, z = np.roll(ids[i], -k) + len(points)
        if size == 1:
            triangles.extend([(a, x, c), (x, b, c)])
        elif size == 2:
            triangles.append((x, b, y))
            if np.linalg.norm(points[a] - mid[y - len(points)]) < np.linalg.norm(
                points[c] - mid[x - len(points)]
            ):
                triangles.extend([(a, x, y), (a, y, c)])
            else:
                triangles.extend([(a, x, c), (x, y, c)])
        else:
            triangles.extend([(a, x, z), (b, y, x), (c, z, y), (x, y, z)])
    return np.vstack((points, mid)), np.vstack((faces[counts == 0], triangles))


def refine_ear(p, f, views):
    """정면·후면에 노출된 면의 변을 제외하고 측면 귀 내부를 양쪽 함께 세분화한다."""
    protected = np.zeros(len(f), bool)
    for slot in SLOTS:
        origin, axes = review.camera(slot, views)
        index, _ = review.visible_triangle_samples(p * 1000 @ axes.T + origin, f)
        if slot == review.SIDE:
            area = region(slot, index >= 0)
            chosen = f[np.unique(index[area & (index >= 0)])]
        else:
            protected[np.unique(index[index >= 0])] = True
    distance, mirror = cKDTree(p).query(p * surface.REFLECTION)
    if distance.max() > 1e-7:
        raise ValueError("대칭 대응점이 없습니다.")

    def edge_codes(triangles):
        edges = np.stack((triangles, np.roll(triangles, -1, axis=1)), axis=2).reshape(
            -1, 2
        )
        edges = np.sort(edges.astype(np.int64), axis=1)
        return edges[:, 0] * len(p) + edges[:, 1]

    blocked = f[protected]
    allowed = np.setdiff1d(
        edge_codes(chosen), edge_codes(np.vstack((blocked, mirror[blocked])))
    )
    edges = np.column_stack(divmod(allowed, len(p)))
    edges = edges[np.linalg.norm(p[edges[:, 0]] - p[edges[:, 1]], axis=1) > 0.0009]
    return split_patch(p, f, np.vstack((edges, mirror[edges])))


def check_shell(points, faces):
    """안구는 제외하고 피부 전체가 하나의 닫힌 연결 성분인지 검사한다."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    edges = np.stack((faces, np.roll(faces, -1, axis=1)), axis=2).reshape(-1, 2)
    graph = coo_matrix(
        (np.ones(len(edges)), edges.T), shape=(len(points), len(points))
    ).tocsr()
    if connected_components(graph, directed=False, return_labels=False) != 1:
        raise ValueError("귀와 두상이 하나의 피부 메시로 연결되어야 합니다.")
    if (graph != graph.T).nnz or np.any(graph.data != 1):
        raise ValueError("피부에 열린 경계 또는 중복 변이 있습니다.")


ARC_GAPS = "anteriorNonpositiveSamples"
ARC_ROWS = np.arange(183, 224)
ARC_LEFT = 168
ARC_RIGHT = 190


def anterior_path(reference, full):
    """두상 전체에서 계산한 국소 높이로 앞쪽 이륜 후보를 추적한다."""
    relief = review.relief(reference, full)
    window = relief[ARC_ROWS, ARC_LEFT:ARC_RIGHT]
    valid = full[ARC_ROWS, ARC_LEFT:ARC_RIGHT]
    peaks = np.where(valid, window, -np.inf)
    if not np.all(np.max(peaks, axis=1) > 0):
        raise ValueError("원화 이륜의 양의 능선을 찾지 못했습니다.")
    return ARC_LEFT + np.argmax(peaks, axis=1)


def align_anterior(points, faces, views, data, controls):
    """r27.170 기준으로 능선과 안쪽 골을 함께 이동하고 연결된 피부의 앞면 깊이를 보정한다."""
    amplitude, width, crest = controls
    _, visible = render(points, faces, views, review.SIDE)
    columns = anterior_path(
        data[f"{DEPTH_KEY}{review.SIDE}"],
        visible & data[f"{cut.MASK_KEY}{review.SIDE}"],
    )
    mirrored = points.copy()
    mirrored[:, 0] = -abs(points[:, 0])
    origin, axes = review.camera(review.SIDE, views)
    x, y, z = (mirrored * 1000 @ axes.T + origin).T
    origin, axes = review.camera(review.FRONT, views)
    front = mirrored * 1000 @ axes.T + origin
    _, mask = render(points, faces, views, review.FRONT)
    clearance = map_coordinates(
        distance_transform_edt(mask), front[:, 1::-1].T, order=1
    )
    curve = np.interp(y, ARC_ROWS, gaussian_filter1d(columns.astype(float), 1.5))
    smooth = fresh.head.smooth
    support = (
        smooth((y - 187) / 5)
        * smooth((202 - y) / 5)
        * smooth((z - 65) / 10)
        * smooth((clearance - 3) / 9)
    )
    correction = paired_depth_shift(points, faces, views, data)
    result = points.copy()
    result[:, 0] += (
        np.sign(points[:, 0])
        * 0.001
        * amplitude
        * support
        * (
            crest * np.exp(-0.5 * ((x - curve) / width) ** 2)
            - np.exp(-0.5 * ((x - curve + 6) / 3) ** 2)
        )
    )
    result[:, 1] -= (
        0.00051
        * np.exp(-0.5 * ((x - 177) / 5) ** 2 - 0.5 * ((y - 180) / 5) ** 2)
        * smooth((clearance - 1) / 5)
        * smooth((z - 63) / 13)
    )
    result[:, 2] += (
        0.00028
        * correction
        * smooth((x - 165) / 10)
        * smooth((222 - y) / 12)
        * smooth((y - 192) / 8)
    )
    return result


def section_segments(screen, faces, column):
    """정사영한 삼각형을 세로 평면으로 잘라 양 끝점 쌍을 반환한다."""
    triangles = screen[faces]
    left = triangles[:, :, 0].min(axis=1)
    right = triangles[:, :, 0].max(axis=1)
    triangles = triangles[(left <= column) & (column < right)]
    following = np.roll(triangles, -1, axis=1)
    cuts = (triangles[:, :, 0] <= column) != (following[:, :, 0] <= column)
    # 이웃 면에서 공유 변을 반대로 순회해도 같은 끝점부터 보간한다.
    a, b = triangles[cuts], following[cuts]
    forward = a[:, :1] < b[:, :1]
    start = np.where(forward, a, b)
    direction = np.where(forward, b, a) - start
    intersections = (
        start + direction * ((column - start[:, 0]) / direction[:, 0])[:, None]
    )
    return intersections.reshape(-1, 2, 3).transpose(1, 0, 2)


def posterior_limit(screen, faces, row, lateral_mm):
    """가로 단면을 외측 깊이 하한으로 잘라 남은 선분 중 가장 뒤쪽의 측면 x를 구한다."""
    first, last = section_segments(screen[:, [1, 0, 2]], faces, row)
    ends = np.concatenate((first, last))
    outer = ends[ends[:, 2] >= lateral_mm, 1]
    crossing = (first[:, 2] >= lateral_mm) != (last[:, 2] >= lateral_mm)
    start = first[crossing]
    delta = last[crossing] - start
    clipped = start[:, 1] + (lateral_mm - start[:, 2]) * delta[:, 1] / delta[:, 2]
    candidates = np.concatenate((outer, clipped))
    if not candidates.size or not np.isfinite(candidates).all():
        raise ValueError("외측 단면의 후방 경계를 찾지 못했습니다.")
    return float(candidates.min())


def helix_limits(parts, aligned, samples):
    """r27.174의 외측 78mm 이상 구간에서 목표와 물리적 경계를 별도로 기록한다."""
    origin, axes = review.camera(review.SIDE, aligned)
    screen = parts[0] * 1000 @ axes.T + origin
    return [
        posterior_limit(screen, parts[1], sample["row"], 78)
        for sample in samples[HELIX]
    ]


def section_depth(screen, faces, column, rows):
    """정사영한 메시를 세로 평면과 교차시켜 각 높이의 가장 가까운 깊이를 반환한다."""
    first, last = section_segments(screen, faces, column)
    valid = last[:, 1] != first[:, 1]
    first, last = first[valid], last[valid]
    delta = last - first
    fraction = (np.asarray(rows)[:, None] - first[:, 1]) / delta[:, 1]
    depths = first[:, 2] + fraction * delta[:, 2]
    result = np.max(
        np.where((fraction >= 0) & (fraction <= 1), depths, -np.inf),
        axis=1,
        initial=-np.inf,
    )
    if not np.isfinite(result).all():
        raise ValueError("단면에서 표면을 찾지 못했습니다.")
    return result


TEMPLE_COLUMNS = range(175, 246)
TEMPLE_ROWS = np.arange(152, 179)


def section_dips(screen, faces, columns, rows):
    """각 열에서 양 끝을 잇는 직선보다 안쪽으로 들어간 최대 거리와 위치를 기록한다."""
    rows = np.asarray(rows)
    if rows.ndim != 1 or len(rows) < 3 or not np.all(np.diff(rows) > 0):
        raise ValueError("단면 높이는 증가하는 순서로 세 개 이상 지정하세요.")
    fraction = (rows - rows[0]) / (rows[-1] - rows[0])
    x = screen[faces, 0]
    left, right = x.min(axis=1), x.max(axis=1)
    samples = []
    for column in columns:
        candidates = faces[(left <= column) & (column < right)]
        depths = section_depth(screen, candidates, column, rows)
        dip = depths[0] + (depths[-1] - depths[0]) * fraction - depths
        peak = dip.argmax()
        samples.append(
            {
                "column": int(column),
                "row": float(rows[peak]),
                "depthMm": float(dip[peak]),
            }
        )
    return samples


def temple_adjustment(points, faces, views, data, strength, soft=False, junction=False):
    """r27.171의 관자놀이 홈을 측면 단면과 정면 전체 두상의 깊이 분포로 보정한다."""
    side, axes = review.camera(review.SIDE, views)
    mirror = points.copy()
    mirror[:, 0] = -abs(mirror[:, 0])
    x, y, z = (mirror * 1000 @ axes.T + side).T
    origin, front_axes = review.camera(review.FRONT, views)
    front = mirror * 1000 @ front_axes.T + origin
    front_depth, visible = render(points, faces, views, review.FRONT)
    reference = data[f"{DEPTH_KEY}{review.FRONT}"]
    common = visible & data[f"{cut.MASK_KEY}{review.FRONT}"]
    coords = front[:, 1::-1].T
    clearance = map_coordinates(distance_transform_edt(visible), coords, order=1)
    smooth = fresh.head.smooth
    result = points.copy()
    depth, _ = render(points, faces, views, review.SIDE)
    mix = np.clip((np.arange(len(depth))[:, None] - 152) / 26, 0, 1)
    baseline = (1 - mix) * depth[152] + mix * depth[178]
    residual = gaussian_filter(np.clip(baseline - depth, -2.5, 2.5), (0.9, 4))
    shift = map_coordinates(residual, [y, x], order=1)
    lateral = (
        smooth((x - 188) / 15)
        * smooth((285 - x) / 35)
        * smooth((z - 54) / 12)
        * smooth((y - 152) / 9)
        * smooth((178 - y) / 9)
    )
    result[:, 0] += (
        np.sign(points[:, 0])
        * 0.00085
        * lateral
        * shift
        * smooth((clearance - 0.75) / 4)
    )
    local, actual = [review.relief(field, common) for field in (reference, front_depth)]
    delta = local * actual[common].std() / local[common].std() - actual
    low, high = np.percentile(reference[common], [5, 95])
    near, far = np.percentile(front_depth[common], [5, 95])
    target = (reference - low) * (far - near) / (high - low) + near

    def projected(residual, limit, sigma):
        field = gaussian_filter(
            np.where(common, np.clip(residual, -limit, limit), 0), sigma
        )
        return map_coordinates(field, coords, order=1)

    weight = smooth((x - 206) / 28) * smooth((front[:, 0] - 93) / 6)
    detail = (
        projected(delta, 4, 2)
        * smooth((141 - front[:, 0]) / 20)
        * smooth((y - 141) / 16)
        * smooth((181 - y) / 17)
    )
    volume = (
        projected(target - front_depth, 3, 4 if soft else 3)
        * smooth((146 - front[:, 0]) / 20)
        * smooth((y - 130) / 24)
        * smooth((182 - y) / 17)
    )
    result[:, 2] += (
        weight * ((0.65 if soft else 1.0) * detail + volume * strength) * 0.001
    )
    if junction:
        # r27.173의 측면 잔차에서 상단 홈과 그 아래 돌출을 반대 방향으로 조절한다.
        hollow = np.exp(-(((x - 180) / 13) ** 2) - ((y - 165) / 4) ** 2)
        bulge = np.exp(-(((x - 181) / 5) ** 2) - ((y - 176) / 4) ** 2)
        envelope = smooth((clearance - 1.1) / 4) * smooth((z - 60) / 10)
        shift_mm = 0.52 * (hollow - 0.5 * bulge) * envelope
        result[:, 0] = points[:, 0] + np.sign(points[:, 0]) * shift_mm * 0.001
        result[:, 2] = points[:, 2] + 0.15 * (result[:, 2] - points[:, 2])
    return result


def run(
    root,
    source,
    out,
    gain,
    publish_review,
    iterations=1,
    setback_mm=0.0,
    structure_fit=False,
    profile=None,
    subdivide=False,
    ridge=False,
    upper=None,
    anterior=None,
    temple=False,
    soft=False,
    junction=False,
    outer_helix=False,
    spread=False,
    concha=False,
    pocket=False,
    rounded=False,
):
    if rounded:
        if pocket:
            raise ValueError("곡면 보정은 단독으로 실행합니다.")
        pocket = True
    if pocket:
        if spread or outer_helix or concha:
            raise ValueError("이개강 안쪽 보정은 단독으로 실행합니다.")
        concha = True
    if concha and not pocket:
        spread = True
    if spread:
        outer_helix = True
    if outer_helix or pocket:
        if ridge or soft or junction or temple or subdivide:
            raise ValueError("외측 이륜 정합은 단독으로 실행합니다.")
        ridge = True
    if junction:
        soft = True
    if soft:
        temple = True
    if temple:
        if ridge or upper is not None or anterior is not None or subdivide:
            raise ValueError("관자놀이 보정은 단독으로 실행합니다.")
        ridge = True
    if anterior is not None:
        if (
            ridge
            or upper is not None
            or len(anterior) != 3
            or not (
                0 < anterior[0] <= 2 and 1 <= anterior[1] <= 6 and 0 <= anterior[2] <= 1
            )
        ):
            raise ValueError("앞 이륜 보정값과 모드를 확인하세요.")
        ridge = True
    if upper is not None:
        if ridge or len(upper) != 3 or not all(0 <= v <= 1 for v in upper):
            raise ValueError("상단 보정 강도 3개를 0~1로 지정하세요.")
        ridge = True
    if ridge and (
        profile is not None or structure_fit or setback_mm or iterations != 1
    ):
        raise ValueError("능선 이동은 독립적으로 실행합니다.")
    if profile is not None and (
        not structure_fit
        or iterations != 1
        or len(profile) != 5
        or not np.isfinite(profile).all()
        or min(profile) < 0
        or max(profile) > 1.25
    ):
        raise ValueError("구조별 강도는 단일 구조 보정에서 0~1.25로 지정합니다.")
    if structure_fit and setback_mm:
        raise ValueError("귀 배치와 구조 보정은 분리해서 실행하세요.")
    if not 0 <= setback_mm <= 10:
        raise ValueError("후방 이동 범위는 0~10mm입니다.")
    if not 1 <= iterations <= 12 or not 0 < gain <= 1:
        raise ValueError("반복 횟수는 1~12, 강도는 0 초과 1 이하여야 합니다.")
    views, archive, prior = inputs(root, source)
    aligned = cut.aligned_views(views)
    model = geometry.parse_binary_model(
        (source / stage.MODEL).read_bytes(), readonly=True
    )
    parts = [surface.read_part(model, i)[2:4] for i in range(3)]
    original, original_faces = parts[0]
    check_shell(original, original_faces)
    p, f = refine_ear(original, original_faces, aligned) if subdivide else parts[0]
    with np.load(archive) as data:
        q = place_ear(p, aligned, setback_mm)
        for _ in range(iterations):
            if rounded:
                p, f, q = round_pocket(p, f, aligned, gain)
                continue
            if concha:
                q = soften_concha(p, f, aligned, data, gain, pocket)
                continue
            if outer_helix:
                q = align_outer_helix(p, f, aligned, data, gain, spread)
                continue
            if temple:
                q = temple_adjustment(p, f, aligned, data, gain, soft, junction)
                continue
            if anterior is not None:
                q = align_anterior(p, f, aligned, data, anterior)
                continue
            if upper is not None:
                q = align_upper(p, f, aligned, data, upper)
                continue
            if ridge:
                q = align_ridge(p, f, aligned, data, gain)
                continue
            if setback_mm:
                q[:, 2] += paired_depth_shift(q, f, aligned, data) * gain * 0.001
                continue
            q = move(
                q,
                f,
                aligned,
                data[f"{DEPTH_KEY}{review.SIDE}"],
                data[f"{cut.MASK_KEY}{review.SIDE}"],
                gain,
                structure_fit,
            )
        if profile is not None:
            q = apply_profile(p, q, aligned, profile)
        blob = fresh.serialize([(q, f), *parts[1:]])
        saved = geometry.parse_binary_model(blob, readonly=True)
        result = [surface.read_part(saved, i)[2:4] for i in range(3)]
        q = result[0][0]
        check_shell(q, result[0][1])
        stats = {k: prior[k] for k in (MAPPING_HASH, VIEWS_HASH)}
        stats.update(
            minimumFaceCosine=minimum_cosine(p, q, f),
            gain=gain,
            structureFit=structure_fit,
            ridge=ridge,
            temple=temple,
            soft=soft,
            junction=junction,
            outerHelix=outer_helix,
            spread=spread,
            concha=concha,
            pocket=pocket and not rounded,
            rounded=rounded,
            upper=upper,
            anterior=anterior,
            profile=profile,
            addedVertices=len(p) - len(original),
            movedVertices=int(np.count_nonzero(np.linalg.norm(q - p, axis=1) > 1e-8)),
            iterations=iterations,
            setbackMm=setback_mm,
            source=source.name,
            maxShiftMm=float(abs(q - p).max() * 1000),
            symmetryMm=float(cKDTree(q).query(q * surface.REFLECTION)[0].max() * 1000),
        )
        scores = {}
        if concha:
            stats.update(
                conchaSteps=[
                    concha_steps(part, aligned) for part in (parts[0], result[0])
                ]
            )
        if temple:
            origin, axes = review.camera(review.SIDE, aligned)
            stats.update(
                templeSections=[
                    section_dips(
                        vertices * 1000 @ axes.T + origin,
                        triangles,
                        TEMPLE_COLUMNS,
                        TEMPLE_ROWS,
                    )
                    for vertices, triangles in ((original, original_faces), result[0])
                ]
            )
        stats[SILHOUETTE_DIFF] = {}
        for slot in SLOTS:
            ref = data[f"{DEPTH_KEY}{slot}"]
            mask = data[f"{cut.MASK_KEY}{slot}"]
            before, visible = render(original, original_faces, aligned, slot)
            after, valid = render(q, f, aligned, slot)
            stats[SILHOUETTE_DIFF][slot] = int(np.count_nonzero(visible != valid))
            if stats[SILHOUETTE_DIFF][slot]:
                raise ValueError("기존 매핑의 투영 외곽이 바뀌었습니다.")
            common = mask & visible & valid
            scores[slot] = [compare(ref, d, common) for d in (before, after)]
            if slot == review.SIDE:
                if ridge:
                    samples = {}
                    stats[RIDGE_ERROR] = ridge_errors(
                        (ref, before, after), common, samples=samples
                    )
                    stats.update(ridgeSamples=samples)
                    if outer_helix:
                        stats.update(
                            posteriorLimitPx=[
                                helix_limits(part, aligned, samples)
                                for part in (parts[0], result[0])
                            ]
                        )
                stats[ZONE_ERRORS] = side_errors((ref, before, after), common)
                sheet = chart((ref, before, after), common)
                if (
                    upper is not None
                    or anterior is not None
                    or temple
                    or outer_helix
                    or pocket
                ):
                    full = mask & visible & valid
                    columns = anterior_path(ref, full)
                    stats[ARC_GAPS] = [
                        int(
                            np.count_nonzero(
                                review.relief(field, full)[ARC_ROWS, columns] <= 0
                            )
                        )
                        for field in (before, after)
                    ]
                    stats[RIDGE_ERROR].update(
                        ridge_errors((ref.T, before.T, after.T), full.T, UPPER_SECTIONS)
                    )
    stats["headContours"] = scores
    print(stats, flush=True)
    stats["selfIntersections"] = topology.self_intersections(q, f)["count"]
    stats["mapped"], overlay = cut.mapped_scores(result, views, archive)
    print(stats["selfIntersections"], stats["mapped"], flush=True)
    if (
        stats["selfIntersections"]
        or stats["symmetryMm"] > 1e-4
        or any(v["outside"] for v in stats["mapped"].values())
    ):
        raise ValueError("교차·대칭·실루엣 확인")
    out.mkdir(exist_ok=False)
    for name in (mapping.ARCHIVE, mapping.REPORT):
        shutil.copyfile(source / name, out / name)
    (out / stage.MODEL).write_bytes(blob)
    overlay.save(out / cut.MAPPED_CHART)
    sheet.save(out / DETAIL)
    if concha:
        concha_chart((parts[0], result[0]), aligned).save(out / SECTION_CHART)
    stats.update(fresh.draw(root, result, views, out))
    (out / stage.METRICS).write_text(json.dumps(stats, indent=2, allow_nan=False))
    if publish_review:
        if stats["minimumFaceCosine"] < MIN_FACE_COSINE:
            raise ValueError("면 방향 변화가 큽니다.")
        if ridge and any(
            after > before for before, after in stats[RIDGE_ERROR].values()
        ):
            raise ValueError("능선 위치 오차가 증가했습니다.")
        if anterior is not None and stats[ARC_GAPS][1] >= stats[ARC_GAPS][0]:
            raise ValueError("앞 이륜의 함몰 구간이 줄지 않았습니다.")
        check_zones(stats[ZONE_ERRORS])
        if any(
            after[0] > before[0] or after[1] < before[1]
            for pair in scores.values()
            for before, after in zip(*pair, strict=True)
        ):
            raise ValueError("등고선 거리 또는 높이 상관이 악화되어 등록을 보류합니다.")
        stage.register(
            root,
            out,
            {s: {"iou": v} for s, v in stats["iou"].items()},
            label="두상 전체 · 관자놀이 연결" if temple else "정면 매핑 · 귀 측면 조형",
            images={
                stage.work.EVIDENCE: cut.MAPPED_CHART,
                stage.work.EAR_VOLUME: DETAIL,
                stage.work.SHADED: fresh.SHADE,
            },
            integrated=True,
        )


def chart(fields, common, labels=("Reference", "Before", "After")):
    canvas = Image.new("RGB", (1242, 868), "#172132")
    pen = ImageDraw.Draw(canvas)
    inner = binary_erosion(common, iterations=2)
    for i, (field, label) in enumerate(zip(fields, labels, strict=True)):
        value, traces = levels.levels(review.relief(field, common), inner)
        tone = np.where(common, np.clip(40 + value * 165, 0, 255), 16).astype(np.uint8)
        rgb = np.repeat(tone[:, :, None], 3, axis=2)
        for j, line in enumerate(traces):
            rgb[line] = (255, 201, 75) if j == 4 else (75, 221, 223)
        canvas.paste(Image.fromarray(rgb), (414 * i, 40))
        canvas.paste(
            Image.fromarray(rgb[126:310, 78:262]).resize((414, 414)), (414 * i, 454)
        )
        pen.text((414 * i + 12, 12), label, fill="white")
    return canvas


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "out"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--setback-mm", type=float, default=0.0)
    parser.add_argument("--iterations", type=int, default=1)
    parser.add_argument("--structure-fit", action="store_true")
    parser.add_argument(
        "--junction", action="store_true", help="r27.173 관자놀이와 귀 뿌리 연결부 보정"
    )
    parser.add_argument("--soft", action="store_true")
    parser.add_argument("--temple", action="store_true")
    parser.add_argument("--anterior", type=float, nargs=3)
    parser.add_argument("--upper", type=float, nargs=3)
    parser.add_argument("--rounded", action="store_true")
    parser.add_argument("--pocket", action="store_true")
    parser.add_argument("--concha", action="store_true")
    parser.add_argument("--spread", action="store_true")
    parser.add_argument("--outer-helix", action="store_true")
    parser.add_argument("--ridge", action="store_true")
    parser.add_argument("--subdivide", action="store_true")
    parser.add_argument("--profile", type=float, nargs=5)
    parser.add_argument("--gain", type=float, default=0.7)
    parser.add_argument("--publish-review", action="store_true")
    run(**vars(parser.parse_args()))
