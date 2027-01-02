"""측면 반폭을 고정하고 정면 전체 연결선의 높이를 단조 정합한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.optimize import linprog, lsq_linear
from scipy.spatial.transform import Rotation

from scripts import head_ear_panels as p

MID = p.overlay.MID
CENTER = np.array([0, MID, MID])
SIZE = 480
COUNT = 40
MIRROR = "M"
TITLE = "두상 전체 등고선 검수"
FRONT_RANGE = (145, 360)
LIMIT = 1.0


def overlap(width, side):
    """각 높이와 좌우 위치에서 가장 앞쪽에 있는 측면 교점을 찾는다. 미관측은 NaN이다."""
    result = np.full((len(width), len(width)), np.nan)
    for y in range(len(width)):
        extent = np.maximum.accumulate(np.where(side[y], width[y], 0)[::-1])
        index = np.searchsorted(extent, np.abs(np.arange(len(width)) - MID))
        valid = index < len(width)
        result[y, valid] = len(width) - 1 - index[valid]
    return result


def traces(field, mask, front):
    from skimage.measure import find_contours

    levels = np.unique(np.percentile(field[mask], np.linspace(1, 99, COUNT)))
    lines = []
    for level in levels:
        height = np.interp(level, levels[[0, -1]], FRONT_RANGE) if front else level
        for path in find_contours(field, level, mask=mask):
            if len(path) < 10:
                continue
            y, x = path.T
            u = MID - x if front else x
            prefix = p.FRONT if front else p.SIDE
            name = f"{prefix[0].upper()}{len(lines) + 1:03d}"
            lines.append(
                p.Line(
                    name,
                    "정면" if front else "측면",
                    float(level),
                    float(height),
                    np.column_stack((u, y)),
                    None,
                    None,
                )
            )
    if not lines:
        raise ValueError("유효한 연결선 없음")
    return lines


def fit(lines, target):
    # 같은 원화 레벨은 좌우와 분리된 선까지 같은 높이로 유지한다.
    levels, index = np.unique([l.initial for l in lines], return_inverse=True)
    medians = []
    counts = []
    samples = []
    for line in lines:
        u, y = line.xy.T
        z = target[np.rint(y).astype(int), np.rint(MID - u).astype(int)]
        samples.append(z)
    for k in range(len(levels)):
        values = np.concatenate([s for s, i in zip(samples, index) if i == k])
        valid = values[np.isfinite(values)]
        counts.append(len(valid))
        medians.append(np.median(valid) if len(valid) else levels[k])
    if not sum(counts):
        raise ValueError("공통 표본 없음")
    matrix = np.tril(np.ones((len(levels), len(levels))))
    steps = np.diff(levels)
    weights = np.sqrt(np.array(counts) + 1)
    # 원래 간격에서 급변하는 해를 억제한다.
    reg = 10 * np.eye(len(levels))[1:]
    result = lsq_linear(
        np.vstack((matrix * weights[:, None], reg)),
        np.r_[weights * medians, steps * 10],
        bounds=(np.r_[0, steps * 0.51], np.r_[MID * 2, steps * 1.74]),
    )
    if not result.success:
        raise ValueError(result.message)
    return (matrix @ result.x)[index], samples


def local_fit(lines, baseline, samples):
    # 같은 레벨에서 좌우 대칭인 연결선은 세로 범위와 중심축까지의 거리로 묶는다.
    keys = [
        (
            l.raw,
            round(l.xy[:, 1].min(), 5),
            round(l.xy[:, 1].max(), 5),
            round(abs(l.xy[:, 0]).max(), 5),
        )
        for l in lines
    ]
    unique = list(dict.fromkeys(keys))
    idx = np.array([unique.index(k) for k in keys])
    n = len(unique)
    eye = np.eye(n)[idx]
    pairs = p.neighbors(lines)
    constraints = []
    limits = []
    for i, j in pairs:
        step = lines[j].initial - lines[i].initial
        constraints.extend([eye[j] - eye[i], eye[i] - eye[j]])
        limits.extend([1.74 * step, -0.51 * step])
    targets = []
    weights = []
    for z, v in zip(baseline, samples, strict=True):
        good = v[np.isfinite(v)]
        targets.append(np.median(good) if len(good) else z)
        weights.append(len(good) + 1)
    # 표본 중앙값과 1차 전역 배치에서 벗어난 거리를 함께 최소화한다.
    design = np.vstack((eye, eye))
    values = np.r_[targets, baseline]
    slack = -np.eye(len(values))
    matrix = np.vstack(
        (
            np.c_[design, slack],
            np.c_[-design, slack],
            np.pad(np.asarray(constraints).reshape(-1, n), ((0, 0), (0, len(values)))),
        )
    )
    result = linprog(
        np.r_[np.zeros(n), weights, np.array(weights) * 0.2],
        A_ub=matrix,
        b_ub=np.r_[values, -values, limits],
    )
    if not result.success:
        raise ValueError(result.message)
    return result.x[idx]


def grid(groups, levels, *, yaws=p.overlay.YAWS, pitches=p.overlay.PITCHES):
    sheet = Image.new("RGB", (SIZE * len(yaws), SIZE * len(pitches)), p.DARK)
    for i, pitch in enumerate(pitches):
        for j, yaw in enumerate(yaws):
            rot = Rotation.from_euler("yx", [yaw, pitch], degrees=True)
            tile = Image.new("RGB", (SIZE, SIZE), p.DARK)
            draw = ImageDraw.Draw(tile)
            for view, lines in groups.items():
                for line, z in zip(lines, levels[view], strict=True):
                    xyz = p.points(view, line, z) - CENTER
                    xy = rot.apply(xyz * [-1, -1, 1])[:, :2] * [0.96, -0.96] + SIZE / 2
                    draw.line(list(map(tuple, xy)), fill=p.COLORS[view])
            draw.text((6, 6), f"{yaw:+d} / {pitch:+d}", fill="white")
            sheet.paste(tile, (j * SIZE, i * SIZE))
    return sheet


def metrics(samples, heights):
    gap = np.abs(np.concatenate([s - z for s, z in zip(samples, heights, strict=True)]))
    valid = gap[np.isfinite(gap)]
    return {
        "missing": len(gap) - len(valid),
        "matched": len(valid),
        "mean": float(valid.mean()),
        "p90": float(np.percentile(valid, 90)),
        "withinOne": int((valid <= LIMIT).sum()),
    }


def build(revision):
    root = p.head.contract.STUDIO_PROJECT_ROOT / p.head.PROJECT
    folder = root / p.head.REVIEWS / revision
    masks, fields, hashes = p.source_masks(root, whole=True)
    side = masks[p.SIDE]
    # 기존 고정 패널을 재현하는 실험에서만 이전 하단 처리 방식을 사용한다.
    width = p.head.half_width(side, fields[p.SIDE], open_row=None)
    target = overlap(width, side)
    field = fields[p.FRONT]
    mask = masks[p.FRONT]
    front = traces((field + field[:, ::-1]) / 2, mask & mask[:, ::-1], True)
    lateral = traces(width, side, False)
    fixed = [l.initial for l in lateral]
    mirrored = [
        p.Line(MIRROR + l.name, "반대 측면", -l.raw, -l.initial, l.xy, None, None)
        for l in lateral
    ]
    groups = {p.FRONT: front, p.SIDE: lateral + mirrored}
    before = {p.FRONT: [l.initial for l in front], p.SIDE: fixed + [-z for z in fixed]}
    adjusted, samples = fit(front, target)
    after = {**before, p.FRONT: adjusted}
    global_fit = adjusted
    adjusted = local_fit(front, global_fit, samples)
    after[p.FRONT] = adjusted
    report = {
        "globalFit": metrics(samples, global_fit),
        "cacheHashes": hashes,
        "source": p.INPUTS,
        "before": metrics(samples, before[p.FRONT]),
        "after": metrics(samples, adjusted),
    }
    rows = []
    curves = {}
    for view, lines in groups.items():
        for line, z in zip(lines, after[view], strict=True):
            curves[line.name] = p.points(view, line, z)
            rows.append(
                {
                    "id": line.name,
                    "region": line.region,
                    "base": line.initial,
                    "height": z,
                    "lower": 0 if view == p.FRONT else -MID,
                    "upper": 2 * MID if view == p.FRONT else MID,
                    "xy": line.xy.round(2).tolist(),
                }
            )
    ratios = [
        (adjusted[j] - adjusted[i]) / (front[j].initial - front[i].initial)
        for i, j in p.neighbors(front)
    ]
    report["spacing"] = {
        "minimum": min(ratios),
        "maximum": max(ratios),
        "pairs": len(ratios),
    }
    payload = {
        "rows": rows,
        "warnings": [],
        "center": CENTER.tolist(),
        "scale": 0.9,
        "whole": True,
    }
    html = (
        Path(p.__file__)
        .with_name(p.TEMPLATE)
        .read_text()
        .replace("귀 등고선 검수", TITLE)
        .replace("__PANEL_DATA__", json.dumps(payload, allow_nan=False))
    )
    folder.mkdir()
    (folder / p.VIEWER).write_text(html)
    grid(groups, before).save(folder / p.BEFORE)
    grid(groups, after).save(folder / p.AFTER)
    np.savez_compressed(folder / p.TRACES, **curves)
    (folder / p.REPORT).write_text(json.dumps(report, indent=2))
    print(report, len(front), len(lateral))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    args = parser.parse_args()
    if not p.overlay.REVISION.fullmatch(args.revision):
        parser.error("검수 번호 확인 필요")
    build(args.revision)
