"""목 연결부의 단면을 공통 절단 행까지 연장하고 바닥 면은 생성하지 않는다."""

import json
import tempfile
from pathlib import Path

import numpy as np

from scripts import head_ear_panels as p
from scripts import head_open_neck as neck

PART = "_part"


def side_paths(mask, depth):
    """각 행에서 목 앞뒤 경사면을 나눠 Y350 대비 상대 깊이가 같은 교점을 찾는다."""
    from scipy.ndimage import gaussian_filter1d

    profiles = []
    for y in range(neck.ANCHOR, neck.END + 1):
        x = neck.span(mask[y])
        z = gaussian_filter1d(depth[y, x].astype(float), 1.5)
        peak = int(z.argmax())
        halves = []
        for idx in (np.arange(peak + 1), np.arange(len(x) - 1, peak - 1, -1)):
            values = np.maximum.accumulate(z[idx])
            extent = values[-1] - values[0]
            if not np.isfinite(extent) or extent <= 0:
                raise ValueError("측면 목 깊이 정보 부족")
            halves.append((x[idx], (values - values[0]) / extent))
        profiles.append(halves)

    def trace(position):
        branch = int(position > profiles[0][0][0][-1])
        x, level = profiles[0][branch]
        if branch:
            x, level = x[::-1], level[::-1]
        if not x[0] <= position <= x[-1]:
            raise ValueError("측면 목 시작점 이탈")
        ratio = np.interp(position, x, level)
        return [
            np.interp(ratio, row[branch][1], row[branch][0]) for row in profiles[1:]
        ]

    return trace


def extend(points, trace):
    keep = points[:, 1] <= neck.ANCHOR
    if keep.all():
        return [points]
    if not keep.any():
        raise ValueError("연결 단면과 만나지 않는 고립 경로")
    parts = []
    for idx in np.split(
        np.flatnonzero(keep), np.where(np.diff(np.flatnonzero(keep)) > 1)[0] + 1
    ):
        segment = points[idx]
        for start, join in [(True, idx[0] > 0), (False, idx[-1] < len(points) - 1)]:
            if not join:
                continue
            point = segment[0 if start else -1]
            if point[1] != neck.ANCHOR:
                raise ValueError("목 연결 행의 표본 누락")
            tail = np.tile(point, (neck.END - neck.ANCHOR, 1))
            tail[:, 1] = np.arange(neck.ANCHOR + 1, neck.END + 1)
            if trace is not None:
                tail[:, 2] = trace(point[2])
            segment = (
                np.vstack([tail[::-1], segment])
                if start
                else np.vstack([segment, tail])
            )
        parts.append(segment)
    return parts


def repair(curves, trace):
    result = {}
    for key, points in curves.items():
        parts = extend(points, None if key.startswith(p.FRONT[0].upper()) else trace)
        if not np.array_equal(
            np.vstack([v[v[:, 1] <= neck.ANCHOR] for v in parts]),
            points[points[:, 1] <= neck.ANCHOR],
        ):
            raise ValueError("목 위쪽 변경")
        for i, v in enumerate(parts):
            name = key if not i else f"{key}{PART}{i}"
            if name in result or (
                v[:, 1].max() > neck.ANCHOR and v[:, 1].max() != neck.END
            ):
                raise ValueError("목 절단선 또는 경로 ID 오류")
            result[name] = v
    return result


def display(curves):
    groups = {p.FRONT: [], p.SIDE: []}
    levels = {k: [] for k in groups}
    for name, v in curves.items():
        axis = 2 if name.startswith(p.FRONT[0].upper()) else 0
        view = p.FRONT if axis else p.SIDE
        z = v[0, axis]
        groups[view].append(p.Line(name, view, z, z, v[:, [2 - axis, 1]], None, None))
        levels[view].append(z)
    return groups, levels


def verify(curves):
    """절단선까지 모든 연결 경로가 한 행씩 이어지고 끝점에서만 멈춰야 한다."""
    counts = {p.FRONT: 0, p.SIDE: 0}
    for name, v in curves.items():
        y = v[:, 1]
        if y.max() <= neck.ANCHOR:
            continue
        expected = np.arange(neck.ANCHOR, neck.END + 1)
        ends = 0
        for rows in (y, y[::-1]):
            if rows[0] == neck.END:
                if not np.array_equal(rows[: len(expected)], expected[::-1]):
                    raise ValueError("목 끝단 단차 또는 바닥 연결")
                ends += 1
        if not ends or np.sum(y > neck.ANCHOR) != ends * (len(expected) - 1):
            raise ValueError("목 끝선 불일치")
        counts[p.FRONT if name.startswith(p.FRONT[0].upper()) else p.SIDE] += ends
    if not all(counts.values()):
        raise ValueError("정면 또는 측면 목 끝점 누락")
    return counts


def verify_source(root):
    """원화 해시를 확인하고 측면 원본 깊이에서 왜곡 캐시를 재현한다."""
    head = p.head
    path, _ = head.load_source(root)
    cache = root / head.REVIEWS / p.INPUTS[p.SIDE] / head.CACHE
    with tempfile.TemporaryDirectory() as tmp, np.load(cache) as data:
        source = head.prepare(path, head.SIDE, Path(tmp) / p.SIDE)
        for field, key in zip(source, (head.MASK, head.DEPTH, head.RGB), strict=True):
            if not np.array_equal(field, data[key]):
                raise ValueError("측면 원화 캐시 재현 실패")


def experimental_review(root, base, revision):
    """행별 상대 깊이 보간 실험 전용. 원화 등고선 기준본으로 사용하지 않는다."""
    from scripts import head_peak_spacing as fit

    verify_source(root)
    reviews = root / p.head.REVIEWS
    if not all(p.overlay.REVISION.fullmatch(k) for k in (base, revision)):
        raise ValueError("검수 번호 오류")
    src = reviews / base
    dest = reviews / revision
    with np.load(src / p.TRACES) as archive:
        original = dict(archive)
    masks, fields, hashes = p.source_masks(root, whole=True)
    prior = json.loads((src / p.REPORT).read_text())
    if prior["cacheHashes"] != hashes or prior["verifiedHash"] != fit.lock.signature(
        fit.lock.fingerprints(original)
    ):
        raise ValueError("원본 변경")
    curves = repair(original, side_paths(masks[p.SIDE], fields[p.SIDE]))
    front = masks[p.FRONT]
    fit.check_masks(curves, front & front[:, ::-1], masks[p.SIDE])
    groups, levels = display(curves)
    report = {
        "experimental": True,
        "sideDepth": p.INPUTS[p.SIDE],
        "neckEnds": verify(curves),
        "base": base,
        "revision": revision,
        "cacheHashes": hashes,
        "verifiedHash": fit.lock.signature(fit.lock.fingerprints(curves)),
        "anchor": neck.ANCHOR,
        "end": neck.END,
        "outside": 0,
        "upperPreserved": True,
    }
    dest.mkdir()
    np.savez_compressed(dest / p.TRACES, **curves)
    fit.write_review(dest, curves, curves, groups, levels, report)
