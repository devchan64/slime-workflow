"""두상 원본 연결선의 평면 좌표를 고정하고 깊이 간격만 최적화한다."""

import hashlib
import json
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np
from scipy.optimize import linprog
from scipy.sparse import coo_matrix

from scripts import head_full_panels as full
from scripts import head_panel_reach as reach

p = full.p
BASE = reach.BASE
FRONT_KEY = "F"
PROFILE = "profiles-90.png"
TEMPLATE_DATA = "__PANEL_DATA__"
SOURCE_TITLE = "귀 등고선 검수"
MIN_RATIO = 0.51
MAX_RATIO = 1.74
EPS = 1e-7


def fingerprints(curves):
    """선 ID별로 순서, 좌표 수, 평면 좌표의 원시 바이트를 잠근다."""
    hashes = {}
    for key in sorted(curves):
        xyz = curves[key]
        axis = 2 if key.startswith(FRONT_KEY) else 0
        if (
            xyz.ndim != 2
            or xyz.shape[1] != 3
            or not len(xyz)
            or not np.isfinite(xyz).all()
        ):
            raise ValueError("잘못된 좌표")
        if np.ptp(xyz[:, axis]) != 0:
            raise ValueError("한 연결선에 여러 높이가 있습니다.")
        xy = xyz[:, [2 - axis, 1]]
        digest = hashlib.sha256(f"{xy.shape}/{xy.dtype}".encode())
        digest.update(xy.tobytes())
        hashes[key] = digest.hexdigest()
    return hashes


def signature(hashes):
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


def verify(original, candidate):
    if fingerprints(original) != fingerprints(candidate):
        raise ValueError("원본 등고선 형상 변경")
    for name in original:
        if not name.startswith(FRONT_KEY) and not np.array_equal(
            original[name], candidate[name]
        ):
            raise ValueError("측면 높이 변경")


def constraints(lines, z):
    # 기존 간격과 연결선 순서를 동시에 보호한다. 같은 좌우 쌍은 같은 변위를 쓴다.
    keys = {}
    for i, line in enumerate(lines):
        key = (
            line.raw,
            *np.round(
                [line.xy[:, 1].min(), line.xy[:, 1].max(), abs(line.xy[:, 0]).max()], 5
            ),
        )
        if key in keys:
            yield keys[key], i, 0.0, 0.0
        keys[key] = i
    for i, j in p.neighbors(lines):
        step = lines[j].initial - lines[i].initial
        yield i, j, MIN_RATIO * step, MAX_RATIO * step
    for i in range(len(z)):
        for j in np.flatnonzero(z > z[i] + EPS):
            yield i, j, min(0.01, (z[j] - z[i]) / 2), np.inf


def solve(lines, z, samples, radius):
    """양 끝을 고정하고 측면 교점과의 절대 오차 합을 최소화한다."""
    bounds = [
        (v, v) if v in (z.min(), z.max()) else (v - radius, v + radius) for v in z
    ]
    cost = [0.0] * len(z)
    entries, rhs = [], []

    def limit(i, j, a, b, value):
        entries.extend([(len(rhs), i, a), (len(rhs), j, b)])
        rhs.append(value)

    rules = list(constraints(lines, z))
    for i, j, low, high in rules:
        limit(i, j, 1, -1, -low)
        if np.isfinite(high):
            limit(i, j, -1, 1, high)
    for i, values in enumerate(samples):
        points, counts = np.unique(values[np.isfinite(values)], return_counts=True)
        for target, weight in zip([*points, z[i]], [*counts, 0.01], strict=True):
            k = len(cost)
            limit(i, k, 1, -1, target)
            limit(i, k, -1, -1, -target)
            cost.append(weight)
            bounds.append((0, None))
    row, col, val = zip(*entries, strict=True)
    matrix = coo_matrix((val, (row, col)), shape=(len(rhs), len(cost)))
    result = linprog(cost, A_ub=matrix, b_ub=rhs, bounds=bounds)
    if not result.success:
        raise ValueError(result.message)
    fitted = result.x[: len(z)]
    if any(
        not low - EPS <= fitted[j] - fitted[i] <= high + EPS
        for i, j, low, high in rules
    ):
        raise ValueError("간격 또는 순서 위반")
    return fitted


SOURCE_SHA = "66efdb0fbc39c90093aa78f169db8b60425b5642ac947a110c263bd45f6a69a7"


SCALE_KEY = "frontScale"
CANONICAL = "canonical-lines.npz"


def scaled(points, factor, center):
    if type(factor) not in (float, int) or not np.isfinite(factor) or factor <= 0:
        raise ValueError("정면 전체 배율을 확인하세요.")
    return points.copy() if factor == 1 else center + (points - center) * factor


def verify_scale(canonical, actual, factor):
    """부동소수점 역변환은 오차를 측정하고 순방향 재구성은 정확히 일치해야 한다."""
    if canonical.keys() != actual.keys():
        raise ValueError("연결선 목록 변경")
    error = 0.0
    for key, source in canonical.items():
        front = key.startswith(FRONT_KEY)
        expected = scaled(source, factor, full.CENTER) if front else source
        if not np.array_equal(actual[key], expected):
            raise ValueError("공통 배율 외의 형상 변경")
        if front:
            inverse = full.CENTER + (actual[key] - full.CENTER) / factor
            error = max(error, float(abs(inverse - source).max()))
    if error > EPS:
        raise ValueError("정면 역변환 오차 초과")
    return error


def run(base, dest, hashes, front, width, side, radius, factor=1):
    """r27.28을 읽기 전용으로 복원한다. 저장본 검증 실패 시 후보를 남기지 않는다."""
    source = base / p.TRACES
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValueError("r27.28 기준 파일이 다릅니다.")
    with np.load(source, allow_pickle=False) as archive:
        original = dict(archive)
    z = np.array([original[line.name][0, 2] for line in front])
    groups, heights, restored, rows = reach.panels(front, width, side, z)
    verify(original, restored)
    target = full.overlap(width, side)
    initial = reach.distances(front, target)
    projected = [
        replace(line, xy=scaled(line.xy, factor, full.CENTER[:2])) for line in front
    ]
    xy = np.vstack([line.xy for line in projected])
    if np.any(abs(xy - full.CENTER[:2]) > full.MID):
        raise ValueError("정면 패널이 계산 영역을 벗어났습니다.")
    groups[p.FRONT] = projected
    samples = reach.distances(projected, target)
    local = (
        samples
        if factor == 1
        else [full.MID + (v - full.MID) / factor for v in samples]
    )
    fitted = solve(front, z, local, radius / factor)
    heights[p.FRONT] = scaled(fitted, factor, full.MID)
    curves = original.copy()
    for line, height in zip(front, fitted, strict=True):
        xyz = original[line.name].copy()
        xyz[:, 2] = height
        curves[line.name] = xyz
    verify(original, curves)
    canonical = curves
    curves = {
        key: scaled(v, factor, full.CENTER) if key.startswith(FRONT_KEY) else v
        for key, v in canonical.items()
    }
    for row in rows:
        key = row["id"]
        axis = 2 if key.startswith(FRONT_KEY) else 0
        row["xy"] = curves[key][:, [2 - axis, 1]].tolist()
        row["height"] = float(curves[key][0, axis])
    payload = {
        "rows": rows,
        "warnings": [],
        "whole": True,
        "profiles": True,
        "scale": 0.9,
        "center": full.CENTER.tolist(),
        "locked": True,
    }
    if factor != 1:
        payload["previous"] = [
            dict(row, xy=original[row["id"]][:, :2].tolist())
            if row["id"].startswith(FRONT_KEY)
            else row
            for row in rows
        ]
    html = Path(p.__file__).with_name(p.TEMPLATE).read_text()
    html = html.replace(SOURCE_TITLE, full.TITLE).replace(
        TEMPLATE_DATA, json.dumps(payload, allow_nan=False)
    )
    shape = fingerprints(original)
    report = {
        "base": BASE,
        "revision": dest.name,
        "cacheHashes": hashes,
        "radius": radius,
        "before": full.metrics(initial, z),
        "after": full.metrics(samples, heights[p.FRONT]),
        "moved": int(np.sum(abs(z - fitted) > EPS)),
        "sourceHash": SOURCE_SHA,
        "shapeHash": signature(shape),
        "layers": shape,
    }
    if factor != 1:
        previous = np.isfinite(np.concatenate(initial))
        current = np.isfinite(np.concatenate(samples))
        error = abs(
            np.concatenate(samples)
            - np.repeat(heights[p.FRONT], list(map(len, samples)))
        )
        report.update(
            commonMean=float(error[previous & current].mean())
            if (previous & current).any()
            else None,
            recoveredMean=float(error[~previous & current].mean())
            if (~previous & current).any()
            else None,
            frontScale=factor,
            pivot=full.CENTER.tolist(),
            scaledOnly=full.metrics(samples, scaled(z, factor, full.MID)),
            lost=int((previous & ~current).sum()),
            recovered=int((~previous & current).sum()),
        )
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)
        np.savez_compressed(folder / p.TRACES, **curves)
        with np.load(folder / p.TRACES, allow_pickle=False) as saved:
            actual = dict(saved)
        if factor != 1:
            np.savez_compressed(folder / CANONICAL, **canonical)
            with np.load(folder / CANONICAL, allow_pickle=False) as saved:
                canonical = dict(saved)
            report["inverseError"] = verify_scale(canonical, actual, factor)
        verify(original, canonical if factor != 1 else actual)
        if any(not np.array_equal(v, actual[k]) for k, v in curves.items()):
            raise ValueError("저장 후 높이 변경")
        report["verifiedHash"] = signature(
            fingerprints(canonical if factor != 1 else actual)
        )
        full.grid(groups, heights).save(folder / p.AFTER)
        full.grid(groups, heights, yaws=(-90, 90), pitches=(0,)).save(folder / PROFILE)
        (folder / p.VIEWER).write_text(html)
        (folder / p.REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
        folder.rename(dest)
    return report
