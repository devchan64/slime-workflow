"""r27.28의 교점 누락을 추적하고 측면 윤곽 안에서 반폭을 보정한다."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter1d

from scripts import head_ear_panels as p
from scripts import head_full_panels as full

BASE = "r27.28"
MAP = "missing.png"
TABLE = "missing.csv"
CROWN = "crown"
BROW = "forehead"
EAR = "ear"
OTHER = "other"
COLORS = {
    CROWN: (255, 190, 50),
    BROW: (80, 215, 255),
    EAR: (255, 93, 117),
    OTHER: (186, 132, 255),
}
Y, X = p.head.Y, p.head.X
MID = full.MID


def regions(y, u):
    ear = (
        (y >= 162)
        & (y <= 263)
        & (abs(u) >= np.interp(y, p.overlay.EAR_ROOT_ROWS, p.overlay.EAR_ROOT_WIDTHS))
    )
    return np.select([y < 60, y < 155, ear], [CROWN, BROW, EAR], default=OTHER)


def widen(width, side, front, gain):
    # 상단의 짧은 단면과 이륜 외곽에서만 부족한 반폭을 보충한다.
    extent = np.where(front & front[:, ::-1], abs(X - MID), 0).max(1)
    peak = np.where(side, width, 0).max(1)
    need = np.maximum(0, extent - peak)
    deficit = gaussian_filter1d(need, 1.4)[:, None]
    top = np.clip((144 - Y) / 30, 0, 1)
    ear = (
        p.head.ear_weight(X, Y)
        * np.clip((Y - 150) / 12, 0, 1)
        * np.clip((273 - Y) / 10, 0, 1)
    )
    weight = np.where(side, np.clip(width / np.maximum(peak[:, None], 1e-6), 0, 1), 0)
    return width + gain * deficit * weight**2 * np.maximum(top, ear)


def distances(lines, target):
    values = []
    for line in lines:
        u, y = line.xy.T
        values.append(target[y.round().astype(int), (MID - u).round().astype(int)])
    return values


def panels(front, width, side, heights):
    lines = full.traces(width, side, False)
    mirror = [
        p.Line(full.MIRROR + l.name, "반대 측면", -l.raw, -l.initial, l.xy, None, None)
        for l in lines
    ]
    groups = {p.FRONT: front, p.SIDE: lines + mirror}
    levels = {p.FRONT: heights, p.SIDE: [l.initial for l in lines + mirror]}
    curves = {}
    rows = []
    for v, lines in groups.items():
        for l, z in zip(lines, levels[v], strict=True):
            curves[l.name] = p.points(v, l, z)
            rows.append(
                {
                    "id": l.name,
                    "base": z,
                    "height": z,
                    "region": l.region,
                    "xy": l.xy.round(2).tolist(),
                }
            )
    return groups, levels, curves, rows


def stats(values, heights, mask):
    residual = abs(np.concatenate(values) - np.repeat(heights, list(map(len, values))))[
        mask
    ]
    good = residual[np.isfinite(residual)]
    return {
        "missing": len(residual) - len(good),
        "count": len(good),
        "mean": float(good.mean()) if len(good) else None,
        "p90": float(np.percentile(good, 90)) if len(good) else None,
    }


DEFAULT_SPACING = (0.51, 1.74)


def protected_fit(
    lines,
    z,
    prior,
    samples,
    area,
    *,
    focus=None,
    radius_limit=14,
    ear_budget=0,
    spacing=DEFAULT_SPACING,
):
    """기존 비교 축에서 부위별 절대 오차 총합이 증가하지 않게 한다."""
    from scipy.optimize import linprog

    lengths = list(map(len, samples))
    index = np.repeat(np.arange(len(lines)), lengths)
    original = np.concatenate(prior)
    current = np.concatenate(samples)
    eye = np.eye(len(lines))
    rows = []
    limits = []
    for i, j in p.neighbors(lines):
        step = lines[j].initial - lines[i].initial
        rows.extend([eye[j] - eye[i], eye[i] - eye[j]])
        limits.extend([spacing[1] * step, -spacing[0] * step])
    keys = {}
    bounds = []
    for i, line in enumerate(lines):
        x, y = line.xy.T
        key = (line.raw, round(min(y), 5), round(max(y), 5), round(max(abs(x)), 5))
        j = keys.setdefault(key, i)
        if i != j:
            rows.extend([eye[i] - eye[j], eye[j] - eye[i]])
            limits.extend([0, 0])
        radius = radius_limit if np.any(regions(y, x) != OTHER) else 0
        if focus is not None and not np.isin(area[index == i], (CROWN, EAR)).any():
            radius = 0
        bounds.append((z[i] - radius, z[i] + radius))
    base = np.abs(original - z[index])
    restrictions = []
    for name in COLORS:
        keep = (area == name) & np.isfinite(original)
        budget = ear_budget if name == EAR else 0
        restrictions.append((keep, base[keep].sum() + budget * keep.sum()))
    if focus is not None:
        # 신규 이마 표본도 별도로 보호해 사후 탈락하는 해를 피한다.
        keep = (area == BROW) & np.isnan(original) & np.isfinite(current)
        original[keep] = current[keep]
        restrictions.append((keep, abs(current[keep] - z[index[keep]]).sum()))
    matrix = list(np.pad(np.array(rows), ((0, 0), (0, 1))))
    objective = np.r_[np.zeros(len(lines)), 1.0]
    valid = np.isfinite(current)
    weights = np.where(area == EAR, 3.0, 1.0)
    if focus is not None:
        weights = np.where(focus, 1.0, 0.0)
    candidate = z
    # 절댓값 합의 지지평면을 추가한다. 매 반복마다 모든 표본에서 다시 검사한다.
    for _ in range(100):
        feasible = True
        for keep, limit in restrictions:
            error = candidate[index[keep]] - original[keep]
            if abs(error).sum() > limit + 1e-5:
                feasible = False
                slope = np.bincount(index[keep], np.sign(error), minlength=len(z))
                matrix.append(np.r_[slope, 0])
                limits.append(limit - abs(error).sum() + slope @ candidate)
        err = candidate[index[valid]] - current[valid]
        loss = abs(err) @ weights[valid] + 2 * abs(candidate - z).sum()
        slope = np.bincount(
            index[valid], np.sign(err) * weights[valid], minlength=len(z)
        ) + 2 * np.sign(candidate - z)
        matrix.append(np.r_[slope, -1])
        limits.append(slope @ candidate - loss)
        result = linprog(
            objective, A_ub=matrix, b_ub=limits, bounds=bounds + [(0, None)]
        )
        if not result.success:
            raise ValueError(result.message)
        if feasible and loss - result.fun < 0.1:
            return candidate
        candidate = result.x[:-1]
    raise ValueError("보호 조건 수렴 실패")


def build(revision, gain):
    root = p.head.contract.STUDIO_PROJECT_ROOT / p.head.PROJECT
    folder = root / p.head.REVIEWS / revision
    source = folder.parent / BASE
    masks, fields, hashes = p.source_masks(root, whole=True)
    if hashes != json.loads((source / p.REPORT).read_text())["cacheHashes"]:
        raise ValueError("원화 캐시 변경")
    side = masks[p.SIDE]
    field = fields[p.FRONT]
    mask = masks[p.FRONT]
    front = full.traces((field + field[:, ::-1]) / 2, mask & mask[:, ::-1], True)
    # 기존 고정 패널을 재현하는 실험에서만 이전 하단 처리 방식을 사용한다.
    width = p.head.half_width(side, fields[p.SIDE], open_row=None)
    with np.load(source / p.TRACES) as base:
        z = np.array([base[l.name][0, 2] for l in front])
        old = panels(front, width, side, z)
        if set(old[2]) != set(base.files) or any(
            not np.array_equal(base[k], a) for k, a in old[2].items()
        ):
            raise ValueError("기준 패널 불일치")
    u, y = np.vstack([l.xy for l in front]).T
    x = (MID - u).round().astype(int)
    r = y.round().astype(int)
    area = regions(y, u)
    prior = distances(front, full.overlap(width, side))
    missing = np.isnan(np.concatenate(prior))
    updated = widen(width, side, mask, gain)
    samples = distances(front, full.overlap(updated, side))
    remaining = np.isnan(np.concatenate(samples))
    fitted = protected_fit(front, z, prior, samples, area)
    new = panels(front, updated, side, fitted)
    for row, base in zip(new[3][: len(front)], z, strict=True):
        row["base"] = base
    ratios = [
        (fitted[j] - fitted[i]) / (front[j].initial - front[i].initial)
        for i, j in p.neighbors(front)
    ]
    report = {
        "base": BASE,
        "cacheHashes": hashes,
        "gain": gain,
        "changed": int(sum(abs(fitted - z) > 1e-6)),
        "spacing": [float(min(ratios)), float(max(ratios))],
        "regions": {},
    }
    for name, selection in [(k, area == k) for k in COLORS] + [
        ("all", np.ones(len(y), bool))
    ]:
        common = selection & ~missing & ~remaining
        report["regions"][name] = {
            "before": stats(prior, z, selection),
            "after": stats(samples, fitted, selection),
            "fixedBefore": stats(prior, z, common),
            "fixedAfter": stats(prior, fitted, common),
            "recovered": stats(samples, fitted, selection & missing),
        }
    folder.mkdir()
    image = np.zeros((len(mask), len(mask) * 2, 3), np.uint8)
    ids = np.repeat([l.name for l in front], list(map(len, prior)))
    peak = np.where(side, width, 0).max(1)
    with (folder / TABLE).open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "line",
                "x",
                "y",
                "zone",
                "widthShortfall",
                "pixelRoundingOnly",
                "stillMissing",
            ]
        )
        for i in np.flatnonzero(missing):
            gap = abs(u[i]) - peak[r[i]]
            writer.writerow(
                [ids[i], MID - u[i], y[i], area[i], gap, gap <= 0, remaining[i]]
            )
    for index, flags in enumerate((missing, remaining)):
        tile = image[:, index * len(mask) : (index + 1) * len(mask)]
        tile[mask] = 24
        tile[r, x] = 75
        for name, color in COLORS.items():
            sel = flags & (area == name)
            tile[r[sel], x[sel]] = color
    Image.fromarray(image).save(folder / MAP)
    full.grid(*old[:2]).save(folder / p.BEFORE)
    full.grid(*new[:2]).save(folder / p.AFTER)
    np.savez_compressed(folder / p.TRACES, **new[2])
    payload = {
        "rows": new[3],
        "previous": old[3],
        "warnings": [],
        "center": full.CENTER.tolist(),
        "scale": 0.9,
        "whole": True,
    }
    html = (
        Path(p.__file__)
        .with_name(p.TEMPLATE)
        .read_text()
        .replace("귀 등고선 검수", full.TITLE)
        .replace("__PANEL_DATA__", json.dumps(payload, allow_nan=False))
    )
    (folder / p.VIEWER).write_text(html)
    (folder / p.REPORT).write_text(json.dumps(report, indent=2))
    print(report["changed"], report["spacing"])
    for k, v in report["regions"].items():
        print(k, [(a["missing"], round(a["mean"] or 0, 2)) for a in v.values()])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--gain", type=float, default=1.0)
    args = parser.parse_args()
    if not p.overlay.REVISION.fullmatch(args.revision) or not 0 <= args.gain <= 1:
        parser.error("검수 번호와 보정량 확인 필요")
    build(args.revision, args.gain)
