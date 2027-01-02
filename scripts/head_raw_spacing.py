"""원화 셀 좌표에서 직접 뽑은 등고선의 높이만 변경한다. 3D 배치는 별도 단계다."""

import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import label
from skimage.measure import find_contours

from scripts import head_locked_spacing as lock
from scripts import head_plane_outline as outline
from scripts.head_area_panels import AREAS
from scripts.head_contour_sequence import owner

p = lock.p
head = p.head
SOURCE = head.trial.head_sheet.ARCHIVE
SHAPE_SHA = "fd99f696dc4c26df5b9310f776f5ec65dceb355708c6bb132648ea8912fa087f"
ARCHIVE_SHA = "4ee94f229da679e41e077e7664e34816e57bd94d9976b0ee274201385dc12f06"
EDITS = "heights"
BASE = "base"
REVISION = "revision"
PEAK_MODE = "uniformPeak"
REVIEW_MODE = "reviewHeights"
FRONT_START = 155.0
INTERIOR = "interiorRange"
BORDER = "borderDetection"
INTERIOR_SHA = "b5888f3998a2d547757e6467ef27c97d75ca3b9b88507a04da8fb8ad08bbce97"
ALLOWED = {REVIEW_MODE, INTERIOR, PEAK_MODE, BASE, REVISION, EDITS, "project"}
VIEWS = {lock.FRONT_KEY: head.FRONT, "S": head.SIDE}
EDGE_IMAGE = "plane-edges.png"
EDGE_MAP = "plane-edges.json"
LEVEL_COUNT = 128
# r27.143에서 실제로 추출된 양 끝 원시 깊이를 고정한다.
DEPTH_RANGE = {lock.FRONT_KEY: (-1.65, -0.31), "S": (-1.67, -0.39)}


def extract(field, mask, prefix, *, levels=None):
    """고정 간격은 추출할 원시 깊이값만 정한다. 짧은 선과 열린 경계도 모두 보존한다."""
    valid = field[mask]
    if not valid.size or not np.isfinite(valid).all():
        raise ValueError("원화 깊이 누락")
    result = {}
    if levels is None:
        levels = np.linspace(*DEPTH_RANGE[prefix], LEVEL_COUNT)
    for tick, level in enumerate(levels, 1):
        before = len(result)
        for index, path in enumerate(find_contours(field, level, mask=mask)):
            y, x = path.T
            height = np.full_like(x, level)
            key = f"{prefix}{tick:02d}_{index}"
            result[key] = np.column_stack(
                (x, y, height) if prefix == lock.FRONT_KEY else (height, y, x)
            )
        if len(result) == before:
            raise ValueError(f"{prefix} {tick}단계에 등고선이 없습니다.")
    if not result:
        raise ValueError("원화 등고선 없음")
    return result


def planes(field, mask, prefix, curves, levels, *, placement=None):
    """높은 쪽의 4방향 연결 면에 경계 조각을 배정한다. 가림 경계는 임의로 잇지 않는다."""
    packed, edges = {}, {}
    by_level = {}
    for key, line in curves.items():
        if key.startswith(prefix):
            by_level.setdefault(line[0, axis(key)], []).append(key)
    field = field.astype(float)
    for step, level in enumerate(levels, 1):
        labels, count = label(mask & (field > level))
        names = {}
        for index in range(1, count + 1):
            name = f"{prefix}A{step:02d}_{index}"
            if placement is not None:
                placement.initial[name] = float(placement.heights[step - 1])
            names[index] = name
            packed[name] = np.packbits(labels == index, axis=1)
            edges[name] = []
        for key in by_level[level]:
            points = curves[key][:, [2 - axis(key), 1]]
            edges[names[owner(labels, points)]].append(key)
    if not all(edges.values()):
        raise ValueError("경계가 없는 면")
    return packed, edges


def plane_data(root, curves, plans):
    path, _ = head.load_source(root)
    packed, edges = {}, {}
    with np.load(path, allow_pickle=False) as data:
        for prefix, slot in VIEWS.items():
            areas, lines = planes(
                data[head.DEPTH][slot],
                data[head.MASK][slot].astype(bool),
                prefix,
                curves,
                plans[prefix].depths,
                placement=plans[prefix],
            )
            packed.update(areas)
            edges.update(lines)
    return packed, edges


def verify_planes(curves, edges):
    for keys in edges.values():
        if len({curves[key][0, axis(key)] for key in keys}) != 1:
            raise ValueError("한 면의 경계 높이가 갈라졌습니다.")


def move_planes(original, start, edges, edits):
    if not isinstance(edits, dict) or edits.keys() - edges.keys():
        raise ValueError("분리된 면 ID로 높이를 지정하세요.")
    verify_planes(start, edges)
    result = adjust(
        original, start, {key: z for plane, z in edits.items() for key in edges[plane]}
    )
    verify_planes(result, edges)
    return result


def render_edges(curves, edges, path):
    """면은 계산용으로 보관하고 원화 좌표의 경계만 그린다."""
    scale = 3
    span = head.SIZE * scale
    image = Image.new("RGB", (span * 2, span), p.DARK)
    draw = ImageDraw.Draw(image)
    for keys in edges.values():
        for key in keys:
            col = axis(key)
            xy = curves[key][:, [2 - col, 1]] * scale
            if not col:
                xy[:, 0] += span
            draw.line(
                list(map(tuple, xy)), fill=p.COLORS[p.FRONT if col else p.SIDE], width=2
            )
    image.save(path)


def source(root, plans=None, *, interior=False):
    path, _ = head.load_source(root)
    if head.cache.digest(path) != ARCHIVE_SHA:
        raise ValueError("원화 깊이 파일 변경")
    curves = {}
    with np.load(path, allow_pickle=False) as data:
        for prefix, slot in VIEWS.items():
            curves.update(
                extract(
                    data[head.DEPTH][slot],
                    data[head.MASK][slot].astype(bool),
                    prefix,
                    levels=plans[prefix].depths if plans else None,
                )
            )
    if lock.signature(lock.fingerprints(curves)) != (
        INTERIOR_SHA if interior else SHAPE_SHA
    ):
        raise ValueError("원화 등고선 재추출 불일치")
    return curves


def axis(key):
    return 2 if key.startswith(lock.FRONT_KEY) else 0


def verify(original, candidate):
    if lock.fingerprints(candidate) != lock.fingerprints(original):
        raise ValueError("원화 등고선 좌표 또는 경로 변경")
    # 서로 다른 연결선은 동일 원시 깊이와 인접 레벨에도 높이 관계를 강제하지 않는다.
    for prefix in VIEWS:
        keys = [key for key in original if key.startswith(prefix)]
        if not keys:
            continue
        col = axis(keys[0])
        depths = [original[key][0, col] for key in keys]
        low, high = min(depths), max(depths)
        for key, depth in zip(keys, depths, strict=True):
            height = candidate[key][0, col]
            if depth in (low, high):
                if height != depth:
                    raise ValueError("양 끝 레이어 이동")
            elif not low < height < high:
                raise ValueError("최저선 또는 최고선 범위 이탈")


def adjust(original, base, edits):
    verify(original, base)
    if not isinstance(edits, dict) or edits.keys() - original.keys():
        raise ValueError("원화 경로 ID 확인 필요")
    result = base.copy()
    for key, height in edits.items():
        if type(height) not in (int, float) or not np.isfinite(float(height)):
            raise ValueError("연결선마다 유한한 높이 하나만 허용합니다.")
        result[key] = base[key].copy()
        result[key][:, axis(key)] = height
    verify(original, result)
    return result


def contact(depth, mask, opposite, front):
    """최고점과 같은 행의 외곽 픽셀 중심에 맞춘다. 측면은 양쪽에 들어가는 반폭을 쓴다."""
    y, x = np.unravel_index(np.argmax(np.where(mask, depth, -np.inf)), depth.shape)
    row = np.flatnonzero(opposite[y])
    if not len(row):
        raise ValueError("최고점 행에 대응 실루엣이 없습니다.")
    mid = (len(opposite[y]) - 1) / 2
    end = float(row[-1]) if front else float(min(mid - row[0], row[-1] - mid))
    start = FRONT_START if front else 0.0
    if end <= start:
        raise ValueError("최고점 위치와 시작선 확인 필요")
    return [int(x), int(y)], np.linspace(start, end, LEVEL_COUNT)


@dataclass
class LevelPlan:
    point: list[int]
    depths: np.ndarray
    heights: np.ndarray
    initial: dict[str, float] = field(default_factory=dict)
    detection: dict = field(default_factory=dict)


def plan_levels(root, *, interior=False):
    """양 시점의 원시 깊이와 투영 높이를 경로 추출 전에 확정한다."""
    path, _ = head.load_source(root)
    if head.cache.digest(path) != ARCHIVE_SHA:
        raise ValueError("원화 깊이 파일 변경")
    plans = {}
    with np.load(path, allow_pickle=False) as data:
        for prefix, slot in VIEWS.items():
            front = slot == head.FRONT
            other = head.SIDE if front else head.FRONT
            point, heights = contact(
                data[head.DEPTH][slot],
                data[head.MASK][slot].astype(bool),
                data[head.MASK][other].astype(bool),
                front,
            )
            low, high = DEPTH_RANGE[prefix]
            detection = {}
            if interior is None:
                detection = outline.detect_border(
                    data[head.DEPTH][slot], data[head.MASK][slot].astype(bool)
                )
                if detection["insetPx"]:
                    low = detection["minimum"]
            elif interior:
                low = outline.interior_minimum(
                    data[head.DEPTH][slot], data[head.MASK][slot].astype(bool)
                )
            plans[prefix] = LevelPlan(
                point, np.linspace(low, high, LEVEL_COUNT), heights, detection=detection
            )
    return plans


def project_peaks(root, folder, curves, edges, plans):
    """원화 좌표를 보존한 채 별도 투영 높이표로 11방향 검수본을 만든다."""
    full = lock.full
    groups = {p.FRONT: [], p.SIDE: []}
    heights = {p.FRONT: [], p.SIDE: []}
    layout = {}
    path, _ = head.load_source(root)
    with np.load(path) as data:
        for prefix, slot in VIEWS.items():
            front = slot == head.FRONT
            view = p.FRONT if front else p.SIDE
            other = data[head.MASK][head.SIDE if front else head.FRONT].astype(bool)
            plan = plans[prefix]
            point, levels = plan.point, plan.heights
            positions = {}
            outside = total = 0
            for plane, keys in edges.items():
                if not plane.startswith(prefix):
                    continue
                col = axis(keys[0])
                depth = curves[keys[0]][0, col]
                z = float(np.interp(depth, plan.depths, levels))
                positions[plane] = z
                for key in keys:
                    xy = curves[key][:, [2 - col, 1]].copy()
                    if front:
                        xy[:, 0] = full.MID - xy[:, 0]
                    rows = np.floor(xy[:, 1] + 0.5).astype(int).clip(0, len(other) - 1)
                    x = round(z if front else full.MID - z)
                    ok = other[rows, x]
                    if not front:
                        ok &= other[rows, other.shape[1] - 1 - x]
                    outside += int((~ok).sum())
                    total += len(rows)
                    line = p.Line(key, view, depth, z, xy, None, None)
                    groups[view].append(line)
                    heights[view].append(z)
                    if not front:
                        groups[view].append(line)
                        heights[view].append(-z)
            layout[view] = {
                "peakXY": point,
                "first": float(levels[0]),
                "contact": float(levels[-1]),
                "step": float(levels[1] - levels[0]),
                "outside": outside,
                "samples": total,
                "planes": positions,
            }
    outline.sparse_views(folder, full, groups, heights)
    full.grid(groups, heights).save(folder / p.AFTER)
    full.grid(groups, heights, yaws=(-90, 90), pitches=(0,)).save(folder / lock.PROFILE)
    return layout


def run(root, payload):
    """원본을 매번 재추출하고 저장본 재검증이 끝난 뒤에만 검수 폴더를 공개한다."""
    if payload.keys() - ALLOWED:
        raise ValueError("원화 등고선은 heights 간격 조정만 지원합니다.")
    reviews = root / head.REVIEWS
    revision = payload.get(REVISION)
    base = payload.get(BASE, SOURCE)
    if (
        root.name != head.PROJECT
        or reviews.is_symlink()
        or not isinstance(revision, str)
        or not p.overlay.REVISION.fullmatch(revision)
    ):
        raise ValueError("프로젝트 또는 검수 번호 확인 필요")
    dest = reviews / revision
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    interior = payload.get(INTERIOR)
    if INTERIOR in payload and type(interior) is not bool:
        raise ValueError("내부 표본 비교 옵션 오류")
    start = None
    if base != SOURCE:
        if not isinstance(base, str) or not p.overlay.REVISION.fullmatch(base):
            raise ValueError("잘못된 기준 번호")
        folder = reviews / base
        if folder.is_symlink() or any(
            (folder / name).is_symlink() for name in (p.TRACES, p.REPORT)
        ):
            raise ValueError("연결 경로 불가")
        if interior is None:
            prior = json.loads((folder / p.REPORT).read_text())
            if not prior.get(BORDER):
                interior = prior.get(INTERIOR, False)
        with np.load(folder / p.TRACES, allow_pickle=False) as data:
            start = dict(data)
    plans = plan_levels(root, interior=interior)
    detection = {k: v.detection for k, v in plans.items() if v.detection}
    use_interior = bool(interior) or any(v["insetPx"] for v in detection.values())
    original = source(root, plans, interior=use_interior)
    if start is None:
        start = original
    packed, edges = plane_data(root, original, plans)
    result = move_planes(original, start, edges, payload.get(EDITS, {}))
    review = payload.get(REVIEW_MODE, False)
    if type(review) is not bool:
        raise ValueError("높이 검수 옵션 오류")
    mode = payload.get(PEAK_MODE, False)
    if type(mode) is not bool or (
        mode and any(not np.array_equal(result[key], original[key]) for key in original)
    ):
        raise ValueError("최고점 균등 배치는 원화 기본 높이에서만 가능합니다.")
    with tempfile.TemporaryDirectory(dir=reviews) as tmp:
        staged = Path(tmp) / revision
        staged.mkdir()
        np.savez_compressed(staged / p.TRACES, **result)
        with np.load(staged / p.TRACES, allow_pickle=False) as data:
            saved = dict(data)
        verify(original, saved)
        verify_planes(saved, edges)
        np.savez_compressed(staged / AREAS, **packed)
        with np.load(staged / AREAS, allow_pickle=False) as masks:
            if set(masks.files) != set(packed) or any(
                not np.array_equal(masks[k], v) for k, v in packed.items()
            ):
                raise ValueError("면 데이터 저장 불일치")
        (staged / EDGE_MAP).write_text(json.dumps(edges))
        render_edges(saved, edges, staged / outline.RAW_IMAGE)
        path, _ = head.load_source(root)
        with np.load(path) as data:
            masks = {k: data[head.MASK][slot].astype(bool) for k, slot in VIEWS.items()}
        loops, links, stats = outline.build(packed, edges, original, plans, masks, axis)
        for plane, keys in links.items():
            col = axis(keys[0])
            for key in keys:
                loops[key][:, col] = saved[edges[plane][0]][0, col]
        np.savez_compressed(staged / outline.OUTLINES, **loops)
        render_edges(loops, links, staged / EDGE_IMAGE)
        if any(not np.array_equal(saved[key], line) for key, line in result.items()):
            raise ValueError("저장 높이 불일치")
        report = {
            "revision": revision,
            INTERIOR: use_interior,
            BORDER: detection,
            "areaStats": stats,
            "outlineMap": links,
            "base": base,
            "archiveHash": ARCHIVE_SHA,
            "verifiedHash": lock.signature(lock.fingerprints(saved)),
            "counts": {
                prefix: sum(k.startswith(prefix) for k in saved) for prefix in VIEWS
            },
            "planeCounts": {
                prefix: sum(k.startswith(prefix) for k in packed) for prefix in VIEWS
            },
            "planeShape": [head.SIZE, head.SIZE],
            "areaHash": head.cache.digest(staged / AREAS),
            "levelCount": LEVEL_COUNT,
            "sourceDepths": {k: v.depths.tolist() for k, v in plans.items()},
            "initialLevelsPx": {k: v.heights.tolist() for k, v in plans.items()},
            "initialPlanesPx": {
                k: z for plan in plans.values() for k, z in plan.initial.items()
            },
            "heights": {
                plane: float(saved[keys[0]][0, axis(keys[0])])
                for plane, keys in edges.items()
                if saved[keys[0]][0, axis(keys[0])]
                != original[keys[0]][0, axis(keys[0])]
            },
            "sourceCoordinates": True,
            "neckVerified": False,
        }
        if mode or review:
            report[PEAK_MODE if mode else REVIEW_MODE] = project_peaks(
                root, staged, loops, links, plans
            )
        (staged / p.REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
        staged.rename(dest)
    return report
