"""두상 원본 연결선의 평면 좌표를 고정하고 깊이 간격만 최적화한다."""

import hashlib
import json
import tempfile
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


def run(base, dest, hashes, front, width, side, radius):
    """r27.28을 읽기 전용으로 복원한다. 저장본 검증 실패 시 후보를 남기지 않는다."""
    source = base / p.TRACES
    if hashlib.sha256(source.read_bytes()).hexdigest() != SOURCE_SHA:
        raise ValueError("r27.28 기준 파일이 다릅니다.")
    with np.load(source, allow_pickle=False) as archive:
        original = dict(archive)
    z = np.array([original[line.name][0, 2] for line in front])
    groups, heights, restored, rows = reach.panels(front, width, side, z)
    verify(original, restored)
    samples = reach.distances(front, full.overlap(width, side))
    fitted = solve(front, z, samples, radius)
    heights[p.FRONT] = fitted
    curves = original.copy()
    for line, height in zip(front, fitted, strict=True):
        xyz = original[line.name].copy()
        xyz[:, 2] = height
        curves[line.name] = xyz
    verify(original, curves)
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
        "before": full.metrics(samples, z),
        "after": full.metrics(samples, fitted),
        "moved": int(np.sum(abs(z - fitted) > EPS)),
        "sourceHash": SOURCE_SHA,
        "shapeHash": signature(shape),
        "layers": shape,
    }
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        folder = Path(tmp)
        np.savez_compressed(folder / p.TRACES, **curves)
        with np.load(folder / p.TRACES, allow_pickle=False) as saved:
            actual = dict(saved)
        verify(original, actual)
        if any(not np.array_equal(v, actual[k]) for k, v in curves.items()):
            raise ValueError("저장 후 높이 변경")
        report["verifiedHash"] = signature(fingerprints(actual))
        full.grid(groups, heights).save(folder / p.AFTER)
        full.grid(groups, heights, yaws=(-90, 90), pitches=(0,)).save(folder / PROFILE)
        (folder / p.VIEWER).write_text(html)
        (folder / p.REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
        folder.rename(dest)
    return report
