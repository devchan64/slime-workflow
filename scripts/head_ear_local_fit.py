"""고정 검수본에서 지정한 정면 등고선과 직접 인접한 선만 이동한다."""

import argparse
import json

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

from scripts import head_ear_panels as p

HIGHLIGHT = "focus-nine.png"
COLORS = ((255, 210, 38), (76, 255, 187), (255, 114, 221))
BASE = "r27.22"
FOCUS = ("F19", "F22", "F39")
EPS = 0.001


def restore(folder, groups, hashes):
    if json.loads((folder / p.REPORT).read_text())["cacheHashes"] != hashes:
        raise ValueError("원화 캐시 변경")
    levels = {}
    with np.load(folder / p.TRACES) as traces:
        for view, lines in groups.items():
            axis = 2 if view == p.FRONT else 0
            levels[view] = np.array([traces[line.name][0, axis] for line in lines])
            for line, z in zip(lines, levels[view], strict=True):
                if not np.array_equal(traces[line.name], p.points(view, line, z)):
                    raise ValueError(line.name)
    return levels


def fit(lines, base, focus, tolerance):
    pairs = p.neighbors(lines)
    selected = {i for i, line in enumerate(lines) if line.name in focus}
    if not selected or len(selected) != len(focus):
        raise ValueError("대상 등고선 확인 필요")
    active = selected.union(*(pair for pair in pairs if selected.intersection(pair)))
    rows, _ = p.evaluate(lines, base, pairs)
    n = len(lines)
    m = len(pairs)
    # 높이, 이동 절댓값, 인접선 간격 경고 여부 순서로 변수를 둔다.
    lower = base.copy()
    upper = base.copy()
    for i in active:
        row = rows[i]
        margin = (
            tolerance[lines[i].name]
            if i in selected
            else max(row["maxGap"], p.TOLERANCE - EPS)
        )
        lower[i] = row["lower"] - margin
        upper[i] = row["upper"] + margin
    bounds = Bounds(
        np.r_[lower, np.zeros(n + m)], np.r_[upper, np.full(n, np.inf), np.ones(m)]
    )
    eye = np.eye(n)
    diff = np.array(
        [(eye[j] - eye[i]) / (lines[j].initial - lines[i].initial) for i, j in pairs]
    ).reshape(m, n)
    ratios = np.c_[diff, np.zeros((m, n))]
    low = p.SCALE_LOW + EPS
    high = p.SCALE_HIGH - EPS
    constraints = [
        LinearConstraint(np.c_[eye, -eye, np.zeros((n, m))], -np.inf, base),
        LinearConstraint(np.c_[-eye, -eye, np.zeros((n, m))], -np.inf, -base),
        LinearConstraint(np.c_[ratios, np.eye(m) * (low - p.MIN_RATIO)], low, np.inf),
        LinearConstraint(
            np.c_[ratios, np.eye(m) * (high - p.MAX_RATIO)], -np.inf, high
        ),
    ]
    # 경고 한 쌍을 줄이는 것을 전체 이동량 최소화보다 우선한다.
    weight = 1 + np.sum(upper - lower)
    for k, (i, j) in enumerate(pairs):
        if i in selected and j in selected:
            constraints.append(
                LinearConstraint(np.r_[diff[k], np.zeros(n + m)], low, high)
            )
    result = milp(
        np.r_[np.zeros(n), np.ones(n), np.full(m, weight)],
        integrality=np.r_[np.zeros(2 * n), np.ones(m)],
        bounds=bounds,
        constraints=constraints,
    )
    if not result.success:
        raise ValueError(result.message)
    return result.x[:n]


def highlight(groups, before, after):
    sheet = p.grid(groups, after).point(lambda value: int(value * 0.55))
    draw = p.ImageDraw.Draw(sheet)
    size = sheet.width // 3
    for i, pitch in enumerate(p.overlay.PITCHES):
        for j, yaw in enumerate(p.overlay.YAWS):
            rotation = p.Rotation.from_euler("yx", [yaw, pitch], degrees=True)
            center = np.array([j + 0.5, i + 0.5]) * size
            for levels in (before, after):
                for line, z in zip(groups[p.FRONT], levels[p.FRONT], strict=True):
                    if line.name not in FOCUS:
                        continue
                    offset = p.points(p.FRONT, line, z) - p.CENTER
                    xy = (
                        rotation.apply(offset * [-1, -1, 1])[:, :2] * [2.35, -2.35]
                        + center
                    )
                    color = (
                        "white" if levels is before else COLORS[FOCUS.index(line.name)]
                    )
                    draw.line(list(map(tuple, xy)), fill=color, width=2)
    return sheet


def build(revision, tolerance):
    root = p.head.contract.STUDIO_PROJECT_ROOT / p.head.PROJECT
    reviews = root / p.head.REVIEWS
    masks, fields, hashes = p.source_masks(root)
    groups = {v: p.extract(v, masks, fields) for v in p.INPUTS}
    before = restore(reviews / BASE, groups, hashes)
    after = before.copy()
    lines = groups[p.FRONT]
    after[p.FRONT] = fit(
        lines, before[p.FRONT], FOCUS, dict(zip(FOCUS, tolerance, strict=True))
    )
    report = {
        "base": BASE,
        "focus": FOCUS,
        "tolerance": tolerance,
        "cacheHashes": hashes,
        "views": {},
    }
    for line, a, b in zip(lines, before[p.FRONT], after[p.FRONT], strict=True):
        if abs(a - b) > 1e-6:
            print(line.name, round(a, 4), round(b, 4))
    p.export_panels(reviews / revision, groups, before, after, report)
    highlight(groups, before, after).save(reviews / revision / HIGHLIGHT)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument(
        "--tolerance",
        type=float,
        nargs=len(FOCUS),
        default=[p.TOLERANCE - EPS] * len(FOCUS),
    )
    args = parser.parse_args()
    if not p.overlay.REVISION.fullmatch(args.revision):
        parser.error("검수 번호 확인 필요")
    build(args.revision, args.tolerance)
