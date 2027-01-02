"""정면과 측면의 깊이 단면을 4방향 연결 면적으로 보관하고 경계만 투영한다."""

import json
import tempfile
from pathlib import Path

import numpy as np
from scipy.ndimage import find_objects, gaussian_filter, label
from scipy.spatial import cKDTree
from skimage.measure import find_contours

from scripts import head_ear_panels as p
from scripts import head_full_panels as full
from scripts import head_panel_reach as r

BASE = "r27.45"
AREAS = "areas.npz"
PROFILES = "profiles-90.png"
TEMPLATE = "head_area_panels.html"
LIMIT = 2
TRIALS = ((0.1, 0.15), (0.2, 0.3), (0.3, 0.45), (0.4, 0.6), (0.5, 0.75))
TOP = 155
MID = full.MID


HULL_REPORT = "distance.json"
ERROR_VIEW = "distance.png"
ERROR = "ERROR"
PASS = "PASS"


def deviations(items, front, side):
    """반대 시점의 가장 가까운 실루엣 셀까지 평면 거리를 잰다. 경사진 윤곽도 포함한다."""
    distances = {}
    y = np.arange(front.shape[0])
    vertical = np.maximum(abs(y[:, None] - y) - 0.5, 0) ** 2
    if not front.any() or not side.any():
        raise ValueError("실루엣이 비었습니다.")
    for item in items:
        is_front = item["id"].startswith("F")
        mask = side if is_front else front
        axis = item["height"] if is_front else MID - item["height"]
        horizontal = np.maximum(
            0, np.where(mask, abs(np.arange(mask.shape[1]) - axis), np.inf).min(1) - 0.5
        )
        distances[item["id"]] = np.sqrt((vertical + horizontal**2).min(1))
    return distances


def audit(rows, packed, front, side, folder):
    """면적 픽셀 중심을 양쪽 실루엣에 대조한다. 바깥 경계는 반 픽셀까지 셀에 속한다."""
    from PIL import Image

    maps = [np.zeros_like(front), np.zeros_like(side)]
    failures = {}
    offsets = deviations(rows, front, side)
    maximum = 0
    counts = {1: 0, 2: 0, 3: 0}
    upper = 0
    invalid_rows = 0
    severe = [np.zeros_like(front), np.zeros_like(side)]
    total = 0
    for item in rows:
        name = item["id"]
        h = item["height"]
        is_front = name.startswith("F")
        src, dst = (0, 1) if is_front else (1, 0)
        masks = (front, side)
        start, y = item["origin"]
        height, width = item["shape"]
        cells = np.unpackbits(packed[item["mask"]], axis=1, count=width).astype(bool)
        total += int(cells.sum())
        axis = h if is_front else MID - h
        col = int(np.floor(axis + 0.5))
        allowed = np.zeros(height, bool)
        for c in (col - 1, col):
            if 0 <= c < front.shape[1] and abs(axis - c) <= 0.5:
                allowed |= masks[dst][y : y + height, c]
        if (cells & ~masks[src][y : y + height, start : start + width]).any():
            raise ValueError("자체 마스크 이탈")
        bad = cells & ~allowed[:, None]
        if bad.any():
            delta = offsets[name][y : y + height].copy()
            delta[~bad.any(1)] = 0
            invalid_rows += int(np.isinf(delta).sum())
            maximum = max(maximum, float(delta[np.isfinite(delta)].max(initial=0)))
            if is_front:
                upper = max(upper, float(delta[: max(0, TOP - y)].max(initial=0)))
            for limit in counts:
                counts[limit] += int(bad[delta > limit].sum())
            severe[src][y : y + height, start : start + width] |= (
                bad & (delta > LIMIT)[:, None]
            )
            failures[name] = int(bad.sum())
            maps[src][y : y + height, start : start + width] |= bad
    result = {
        "status": ERROR if counts[LIMIT] else PASS,
        "rawStatus": ERROR if failures else PASS,
        "limit": LIMIT,
        "beyond": counts,
        "maxGap": maximum,
        "upperMaxGap": upper,
        "missingRows": invalid_rows,
        "invalidAreas": len(failures),
        "areas": len(rows),
        "invalidCells": sum(failures.values()),
        "cells": total,
        "frontPixels": int(maps[0].sum()),
        "sidePixels": int(maps[1].sum()),
        "upperFrontPixels": int(maps[0][:TOP].sum()),
        "errors": failures,
    }
    if folder is not None:
        image = np.zeros((*np.hstack([front, side]).shape, 3), np.uint8)
        image[np.hstack([front, side])] = (55, 70, 90)
        image[np.hstack(maps)] = (255, 191, 55)
        image[np.hstack(severe)] = (255, 80, 55)
        Image.fromarray(image).save(folder / ERROR_VIEW)
        (folder / HULL_REPORT).write_text(json.dumps(result, indent=2))
    return result


NECK_ROW = int(p.head.CUT)


def components(mask, *, cut_row=None):
    """면적을 보존하고 절단면의 반 픽셀 여백만 공통 접합 행으로 내린다."""
    labels, _ = label(mask)
    for n, (ys, xs) in enumerate(find_objects(labels), 1):
        inside = labels[ys, xs] == n
        paths = []
        padded = np.pad(inside, 1)
        for path in find_contours(padded, 0.5, fully_connected="low"):
            xy = path[:, ::-1] + [xs.start - 1, ys.start - 1]
            if ys.stop - 1 == cut_row:
                xy[:, 1] = np.minimum(xy[:, 1], cut_row)
            paths.append(xy)
        yield inside, (xs.start, ys.start), paths


def sections(field, mask, levels, view, *, offset=0):
    rows = []
    packed = {}
    lines = []
    front = view == p.FRONT
    # 끝을 잘라낸 측면우선 두상에서만 적용한다. 일반 면적의 내부 구멍은 닫는다.
    cut_row = None
    if field.shape == (p.head.SIZE, p.head.SIZE) and not mask[NECK_ROW + 1:].any():
        cut_row = NECK_ROW
    for h in levels:
        for inside, origin, paths in components(mask & (field >= h), cut_row=cut_row):
            name = f"{view[0].upper()}{offset + len(rows) + 1:04d}"
            packed[name] = np.packbits(inside, axis=1)
            for sign in [1] if front else [1, -1]:
                key = name if sign == 1 else full.MIRROR + name
                loops = []
                for path in paths:
                    xy = path.copy()
                    if front:
                        xy[:, 0] = MID - xy[:, 0]
                    loops.append(xy.tolist())
                    lines.append(p.Line(key, view, h, sign * h, xy, None, None))
                rows.append(
                    {
                        "id": key,
                        "mask": name,
                        "height": sign * h,
                        "origin": origin,
                        "shape": inside.shape,
                        "pixels": int(inside.sum()),
                        "loops": loops,
                    }
                )
    return rows, packed, lines


def reconstruct(u, y, z):
    # 선 사이 빈 픽셀을 같은 축의 가까운 표본으로 보간한다.
    coords = np.column_stack([MID - u, y])
    distances, idx = cKDTree(coords).query(
        np.column_stack([r.X.ravel(), r.Y.ravel()]), k=12
    )
    weight = 1 / (0.15 + distances**2)
    depth = ((z[idx] * weight).sum(1) / weight.sum(1)).reshape(r.X.shape)
    return gaussian_filter((depth + depth[:, ::-1]) / 2, 1.2)


def adjust(field, side, target, top_gain, ear_gain):
    edge = np.where(side, r.X, 0).max(1)[:, None]
    mapped = np.where(np.isfinite(target), target, field)
    # 이마에서 안와로 이어지는 구간은 보정량을 줄인다.
    taper = np.clip((TOP - r.Y) / 35, 0, 1)
    upper = field + taper * top_gain * (gaussian_filter(mapped, 2) - field)
    upper = np.where(r.Y < TOP, np.minimum(upper, edge), upper)
    root = np.interp(r.Y, p.overlay.EAR_ROOT_ROWS, p.overlay.EAR_ROOT_WIDTHS)
    weight = (
        np.clip((abs(r.X - MID) - root) / 18, 0, 1)
        * np.clip((r.Y - 162) / 12, 0, 1)
        * np.clip((263 - r.Y) / 12, 0, 1)
    )
    # 귀 외곽은 옆얼굴로 건너뛰는 교점의 영향을 제한한다.
    delta = gaussian_filter(np.clip(mapped - upper, -50, 50), 2)
    return upper + ear_gain * weight * delta


def evaluate(depth, reference, area, recovered, edge):
    result = {}
    for key, select in {
        **{k: area == k for k in r.COLORS},
        "new": recovered,
        "outerEar": recovered & (area == r.EAR),
        "existing": ~recovered,
    }.items():
        err = abs(depth - reference)[select & np.isfinite(reference)]
        result[key] = {
            "count": len(err),
            "mean": float(err.mean()),
            "outside": int(sum((depth > edge + 0.001) & select)),
        }
    return result


def plot(front, side, profiles=False):
    groups = {p.FRONT: front, p.SIDE: side}
    heights = {key: [l.initial for l in lines] for key, lines in groups.items()}
    return (
        full.grid(groups, heights, yaws=(-90, 90), pitches=(0,))
        if profiles
        else full.grid(groups, heights)
    )


def run(root, revision, trial):
    if (
        not isinstance(revision, str)
        or not p.overlay.REVISION.fullmatch(revision)
        or type(trial) is not int
        or not 1 <= trial <= len(TRIALS)
    ):
        raise ValueError("검수 번호와 1~5회 조건을 확인하세요.")
    dest = root / p.head.REVIEWS / revision
    base = dest.parent / BASE
    if (
        root.name != p.head.PROJECT
        or dest.exists()
        or dest.is_symlink()
        or any(
            d.is_symlink()
            or any(
                (d / name).is_symlink() for name in (p.TRACES, p.REPORT, p.head.CACHE)
            )
            for d in [dest.parent, base, *(dest.parent / x for x in p.INPUTS.values())]
        )
    ):
        raise ValueError("원본과 다른 새 검수 위치가 필요합니다.")
    masks, fields, hashes = p.source_masks(root, whole=True)
    if hashes != json.loads((base / p.REPORT).read_text())["cacheHashes"]:
        raise ValueError("캐시 변경")
    side = masks[p.SIDE]
    mask = masks[p.FRONT] & masks[p.FRONT][:, ::-1]
    width = p.head.half_width(side, fields[p.SIDE])
    side = side.copy()
    side[NECK_ROW + 1:] = False
    mask[NECK_ROW + 1:] = False
    expanded = r.widen(width, side, masks[p.FRONT], 1)
    target = full.overlap(expanded, side)
    with np.load(base / p.TRACES) as raw:
        u, y, z = np.vstack([raw[k] for k in raw if k.startswith("F")]).T
    x = (MID - u).round().astype(int)
    row = y.round().astype(int)
    ref = target[row, x]
    recovered = np.isnan(full.overlap(width, side)[row, x]) & np.isfinite(ref)
    edge = np.where(side, r.X, 0).max(1)[row]
    area = r.regions(y, u)
    initial = reconstruct(u, y, z)
    gains = TRIALS[trial - 1]
    candidate = adjust(initial, side, target, *gains)
    # 실제 패널의 최상단을 평가한다. 깊이 분포에 따라 간격을 가변 배치한다.
    levels = np.unique(np.percentile(candidate[mask], np.linspace(0, 100, 81)))
    levels = np.unique(np.r_[levels, np.arange(levels[0], levels[-1], 4)])
    heights = levels[np.searchsorted(levels, candidate, side="right").clip(1) - 1]
    fixed = np.unique(np.percentile(expanded[side], np.linspace(1, 99, full.COUNT)))
    fr, fp, fl = sections(candidate, mask, levels, p.FRONT)
    sr, sp, sl = sections(expanded, side, fixed, p.SIDE)
    report = {
        "base": BASE,
        "revision": revision,
        "trial": trial,
        "gains": gains,
        "cacheHashes": hashes,
        "front": len(fr),
        "side": len(sr),
        "levels": len(levels),
        "coverage": int(mask[row, x].sum()),
        "before": evaluate(z, ref, area, recovered, edge),
        "after": evaluate(heights[row, x], ref, area, recovered, edge),
        "upperOutside": int(
            (
                (heights > np.where(side, r.X, 0).max(1)[:, None]) & mask & (r.Y < TOP)
            ).sum()
        ),
    }
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)
        report["hull"] = audit(fr + sr, {**fp, **sp}, mask, side, folder)
        np.savez_compressed(folder / AREAS, **fp, **sp)
        html = (
            Path(__file__)
            .with_name(TEMPLATE)
            .read_text()
            .replace("__DATA__", json.dumps(fr + sr, separators=(",", ":")))
        )
        (folder / p.VIEWER).write_text(html)
        plot(fl, sl).save(folder / p.AFTER)
        plot(fl, sl, True).save(folder / PROFILES)
        (folder / p.REPORT).write_text(json.dumps(report, indent=2))
        folder.rename(dest)
    return report
