"""정면과 측면의 원화 캐시에서 독립 등고선을 생성한다. 메시를 읽거나 만들지 않는다."""

import argparse
import csv
import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter
from scipy.optimize import Bounds, LinearConstraint, linprog, minimize
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation

from scripts import head_ear_correspondence as ear
from scripts import head_side_first as head
from scripts import head_surface_overlay as overlay

FRONT = "front"
SIDE = "side"
UPPER = "upper"
MIDDLE = "middle"
LOBE = "lobe"
ROOT = "root"
INPUTS = {FRONT: ear.BASE, SIDE: head.SIDE_REV}
COLORS = {FRONT: (60, 151, 255), SIDE: (255, 78, 69)}
DARK = (12, 20, 32)
GOLD = (255, 196, 62)
INITIAL = {FRONT: (136, 188), SIDE: (99, 145)}
QUANTILES = (2, 5, 9, 14, 20, 27, 35, 43, 51, 59, 67, 74, 80, 86, 91, 95, 98)
# 끝이 좁은 상부와 귓불은 윤곽에 더 민감하다. 가림이 심한 뿌리는 대응점의 영향을 줄인다.
EDGE_WEIGHT = {UPPER: 3.0, MIDDLE: 1.0, LOBE: 2.0, ROOT: 1.5}
MATCH_WEIGHT = {UPPER: 0.7, MIDDLE: 1.0, LOBE: 0.8, ROOT: 0.4}
SCALE_LOW = 0.5
SCALE_HIGH = 1.75
WARNING = 2.0
VIEWER = "panels.html"
TEMPLATE = "head_ear_panels.html"
CENTER = np.array([122, 212, 160])
TABLE = "panel-heights.csv"
REPORT = "panel-report.json"
TRACES = "panel-lines.npz"
BEFORE = "before-nine.png"
AFTER = "after-nine.png"
PROFILE = "profiles.png"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
MIN_RATIO = 0.30
MAX_RATIO = 2.25
TOLERANCE = 1.0
NEAR = 5.0


@dataclass
class Line:
    name: str
    region: str
    raw: float
    initial: float
    xy: np.ndarray
    lower: np.ndarray
    upper: np.ndarray


def source_masks(root, *, whole=False):
    masks = {}
    fields = {}
    hashes = {}
    for view, revision in INPUTS.items():
        folder = root / head.REVIEWS / revision
        path = folder / head.CACHE
        digest = head.cache.digest(path)
        if digest != json.loads((folder / head.REPORT).read_text())["cacheHash"]:
            raise ValueError("원화 캐시가 변경됐습니다.")
        hashes[view] = digest
        with np.load(path) as data:
            if (
                int(data["slot"]) != (head.FRONT if view == FRONT else head.SIDE)
                or float(data["minJacobian"]) <= 0
            ):
                raise ValueError("시점 또는 왜곡 좌표 오류")
            field = data[head.DEPTH]
            valid = data[head.MASK]
        if whole:
            mask = valid
        elif view == FRONT:
            root_width = np.interp(
                head.Y, overlay.EAR_ROOT_ROWS, overlay.EAR_ROOT_WIDTHS
            )
            mask = (
                valid
                & (head.Y >= 162)
                & (head.Y <= 263)
                & (overlay.MID - head.X >= root_width)
            )
        else:
            mask = valid & ear.helix()
        masks[view] = mask
        # 전체 셀 안에서 배경 깊이를 제외하고 작은 잡음만 줄인다.
        usable = valid & np.isfinite(field) & (field > -0.74)
        fields[view] = gaussian_filter(np.where(usable, field, 0.0), 0.85) / np.maximum(
            gaussian_filter(usable.astype(float), 0.85), 1e-9
        )
    return masks, fields, hashes


def limits(mask, view):
    left = mask.argmax(1)
    right = head.SIZE - 1 - mask[:, ::-1].argmax(1)
    if view == FRONT:
        return overlay.MID - right, overlay.MID - left
    return left, right


def extract(view, masks, fields):
    from skimage.measure import find_contours

    field = fields[view]
    mask = masks[view]
    levels = np.unique(np.percentile(field[mask], QUANTILES))
    other = SIDE if view == FRONT else FRONT
    low, high = limits(masks[other], other)
    own_low, own_high = limits(mask, view)
    common = mask & masks[other].any(1)[:, None]
    lines = []
    for level in levels:
        start = np.interp(level, levels[[0, -1]], INITIAL[view])
        for trace in find_contours(field, level, mask=common):
            if len(trace) < 8:
                continue
            y, x = trace.T
            row = np.rint(y).astype(int)
            u = overlay.MID - x if view == FRONT else x
            gap = u - own_low[row] if view == FRONT else own_high[row] - u
            region = (
                ROOT
                if np.median(gap) < 6
                else UPPER
                if np.median(y) < 186
                else LOBE
                if np.median(y) >= 235
                else MIDDLE
            )
            name = f"{view[0].upper()}{len(lines) + 1:02d}"
            lines.append(
                Line(
                    name,
                    region,
                    float(level),
                    float(start),
                    np.column_stack((u, y)),
                    low[row],
                    high[row],
                )
            )
    if not lines:
        raise ValueError("추적 가능한 등고선이 없습니다.")
    return lines


def neighbors(lines):
    """원화에서 가까운 서로 다른 높이의 선 사이만 순서와 배율을 제한한다."""
    trees = [cKDTree(line.xy) for line in lines]
    pairs = []
    for i, tree in enumerate(trees):
        for j in range(i + 1, len(lines)):
            if (
                lines[i].raw < lines[j].raw
                and np.isfinite(
                    tree.query(lines[j].xy, distance_upper_bound=NEAR)[0]
                ).any()
            ):
                pairs.append((i, j))
    return pairs


def minimum_slack(lines, matrix, step):
    """모든 선의 높이 범위와 주변 순서를 동시에 만족하는 최소 윤곽 여유를 계산한다."""
    lower = np.array([line.lower.max() for line in lines])
    upper = np.array([line.upper.min() for line in lines])
    identity = np.eye(len(lines))
    rows = np.vstack([matrix, -matrix, identity, -identity])
    slack = np.r_[np.zeros(2 * len(step)), -np.ones(2 * len(lines))]
    rhs = np.r_[MAX_RATIO * step, -MIN_RATIO * step, upper, -lower]
    result = linprog(
        np.r_[np.zeros(len(lines)), 1.0],
        np.column_stack([rows, slack]),
        rhs,
        bounds=[(None, None)] * len(lines) + [(0, None)],
    )
    if not result.success:
        raise ValueError(result.message)
    return float(result.x[-1]), lower, upper


def fit(lines, pairs, target=None, strict=False):
    start = np.array([line.initial for line in lines])
    matrix = np.zeros((len(pairs), len(lines)))
    for k, (i, j) in enumerate(pairs):
        matrix[k, i] = -1
        matrix[k, j] = 1
    step = matrix @ start
    stiffness = 0.65 + 45 / np.maximum(step, 0.3) ** 2
    ids = np.concatenate([np.full(len(line.lower), i) for i, line in enumerate(lines)])
    low = np.concatenate([line.lower for line in lines])
    high = np.concatenate([line.upper for line in lines])
    # 긴 선에서도 소수의 윤곽 이탈점이 내부 표본 수에 묻히지 않게 한다.
    if target is None:
        target = (start, np.zeros_like(start))
    aim, weights = target
    weights = weights * np.array([MATCH_WEIGHT[line.region] for line in lines])
    edge_weights = np.array([EDGE_WEIGHT[line.region] for line in lines])[ids]

    def objective(z):
        residual = z[ids] - np.clip(z[ids], low, high)
        shift = z - start
        slope = matrix @ shift
        gap = z - aim
        loss = (
            18 * edge_weights @ residual**2
            + 2 * shift @ shift
            + stiffness @ slope**2
            + weights @ gap**2
        )
        gradient = (
            18 * np.bincount(ids, edge_weights * residual, minlength=len(lines))
            + 2 * shift
            + matrix.T @ (stiffness * slope)
            + weights * gap
        )
        return loss / 200, gradient / 100

    constraints = (
        [LinearConstraint(matrix, MIN_RATIO * step, MAX_RATIO * step)] if pairs else []
    )
    bounds = None
    if strict:
        needed, minimum, maximum = minimum_slack(lines, matrix, step)
        if needed > TOLERANCE:
            raise ValueError("허용 범위 안에서 높이 순서를 유지할 수 없습니다.")
        margin = max(needed, TOLERANCE - 0.001) if needed > 0 else 0.0
        bounds = Bounds(minimum - margin, maximum + margin)
    result = minimize(
        objective,
        start,
        bounds=bounds,
        jac=True,
        constraints=constraints,
        method="SLSQP",
        options={"maxiter": 300, "ftol": 1e-7},
    )
    if not result.success:
        raise ValueError(result.message)
    return result.x


def evaluate(lines, heights, pairs):
    data = []
    for line, z in zip(lines, heights, strict=True):
        lo = float(line.lower.max())
        hi = float(line.upper.min())
        dist = abs(z - np.clip(z, line.lower, line.upper))
        data.append(
            {
                "id": line.name,
                "region": line.region,
                "raw": line.raw,
                "initial": line.initial,
                "height": float(z),
                "lower": lo,
                "upper": hi,
                "conflict": lo > hi + 2 * TOLERANCE,
                "outside": int((dist > TOLERANCE).sum()),
                "samples": len(dist),
                "maxGap": float(dist.max()),
            }
        )
    ratios = [
        {
            "from": lines[i].name,
            "to": lines[j].name,
            "ratio": float(
                (heights[j] - heights[i]) / (lines[j].initial - lines[i].initial)
            ),
        }
        for i, j in pairs
    ]
    return data, ratios


def points(view, line, z):
    u, y = line.xy.T
    other = np.full_like(y, z)
    return np.column_stack([u, y, other] if view == FRONT else [other, y, u])


def cloud(view, lines, levels):
    return np.vstack(
        [points(view, line, z) for line, z in zip(lines, levels, strict=True)]
    )


def alignment(groups, levels):
    """서로 다른 축의 높이를 직접 빼지 않고 공통 공간에서 가장 가까운 선 표본을 찾는다."""
    clouds = {v: cloud(v, groups[v], levels[v]) for v in INPUTS}
    metrics = {}
    targets = {}
    for v, other, axis in ((FRONT, SIDE, 2), (SIDE, FRONT, 0)):
        source = clouds[v]
        dest = clouds[other]
        dist, idx = cKDTree(dest).query(source)
        match = dest[idx]
        # 멀리 떨어진 선은 가림 후보로 남긴다. 가까운 선만 제한적으로 당긴다.
        w = (
            np.exp(-((dist / 6) ** 2))
            * (dist < 12)
            * (abs(source[:, 1] - match[:, 1]) < 4)
        )
        ids = np.repeat(np.arange(len(groups[v])), [len(line.xy) for line in groups[v]])
        total = np.bincount(ids, w)
        aim = np.bincount(ids, w * match[:, axis]) / np.maximum(1e-8, total)
        targets[v] = (aim, np.minimum(total, 55) * 0.55)
        metrics[v] = {"mean": float(dist.mean()), "p90": float(np.percentile(dist, 90))}
    return metrics, targets


def refine(groups, levels, strict):
    for _ in range(5):
        _, targets = alignment(groups, levels)
        levels = {
            v: fit(lines, neighbors(lines), targets[v], strict)
            for v, lines in groups.items()
        }
    return levels


def grid(groups, heights):
    size = 340
    sheet = Image.new("RGB", (size * 3, size * 3), DARK)
    for i, pitch in enumerate(overlay.PITCHES):
        for j, yaw in enumerate(overlay.YAWS):
            rotation = Rotation.from_euler("yx", [yaw, pitch], degrees=True)
            layers = []
            for view, lines in groups.items():
                image = Image.new("L", (size * 2, size * 2))
                draw = ImageDraw.Draw(image)
                for line, z in zip(lines, heights[view], strict=True):
                    p = points(view, line, z) - CENTER
                    xy = rotation.apply(p * [-1, -1, 1])[:, :2] * [4.7, -4.7] + size
                    draw.line(list(map(tuple, xy)), fill=255, width=2)
                layers.append(np.asarray(image) > 0)
            tile = np.full((size * 2, size * 2, 3), DARK, np.uint8)
            for view, layer in zip(groups, layers, strict=True):
                tile[layer] = COLORS[view]
            tile[layers[0] & layers[1]] = 255
            panel = Image.fromarray(tile).resize((size, size), Image.Resampling.LANCZOS)
            ImageDraw.Draw(panel).text(
                (10, 8),
                f"yaw {yaw:+d}    pitch {pitch:+d}",
                fill="white",
                font=ImageFont.truetype(FONT, 13),
            )
            sheet.paste(panel, (size * j, size * i))
    return sheet


def profile(groups, results):
    image = Image.new("RGB", (1200, 650), DARK)
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype(FONT, 16)
    for idx, view in enumerate((FRONT, SIDE)):
        left = idx * 600
        draw.text(
            (left + 20, 12),
            view.upper() + "   |   source lines / opposite-view stack",
            font=font,
            fill=COLORS[view],
        )
        count = 0
        for line, row in zip(groups[view], results[view], strict=True):
            flag = (
                row["conflict"]
                or row["maxGap"] > WARNING
                or abs(row["height"] - row["initial"]) > 9
            )
            color = GOLD if flag else COLORS[view]
            u, y = line.xy.T
            xp = left + 20 + (150 - u if view == FRONT else u - 120) * 3.6
            yp = 70 + (y - 160) * 4.9
            draw.line(list(zip(xp, yp)), fill=color, width=2)
            x = left + 300 + (row["height"] - (120 if view == FRONT else 90)) * 3.5
            draw.line((x, yp.min(), x, yp.max()), fill=color, width=2)
            if flag:
                draw.text((xp[0], yp[0]), line.name, font=font, fill=GOLD)
                draw.text(
                    (x + 4, yp.min() + count * 20), line.name, font=font, fill=GOLD
                )
                count += 1
        draw.text(
            (left + 20, 605),
            "Gold = gap >2px, shift >9px or conflicting limits",
            font=font,
            fill=GOLD,
        )
    return image


def build(root, folder, strict=False):
    masks, fields, hashes = source_masks(root)
    groups = {v: extract(v, masks, fields) for v in INPUTS}
    before = {}
    after = {}
    report = {"strict": strict, "cacheHashes": hashes, "views": {}}
    for v, lines in groups.items():
        pairs = neighbors(lines)
        before[v] = [line.initial for line in lines]
        after[v] = fit(lines, pairs, strict=strict)
    after = refine(groups, after, strict)
    export_panels(folder, groups, before, after, report)


def export_panels(folder, groups, before, after, report):
    data = {}
    curves = {}
    report["distanceBefore"] = alignment(groups, before)[0]
    report["distanceAfter"] = alignment(groups, after)[0]
    for v, lines in groups.items():
        pairs = neighbors(lines)
        old, _ = evaluate(lines, before[v], pairs)
        data[v], ratios = evaluate(lines, after[v], pairs)
        for row, base in zip(data[v], before[v], strict=True):
            row["base"] = float(base)
        report["views"][v] = {
            "lines": len(lines),
            "samples": sum(r["samples"] for r in old),
            "outsideBefore": sum(r["outside"] for r in old),
            "outsideAfter": sum(r["outside"] for r in data[v]),
            "conflicts": [r["id"] for r in data[v] if r["conflict"]],
            "scales": ratios,
        }
        matrix = (
            np.eye(len(lines))[[j for i, j in pairs]]
            - np.eye(len(lines))[[i for i, j in pairs]]
        )
        report["views"][v]["minimumSlack"] = minimum_slack(
            lines, matrix, matrix @ [line.initial for line in lines]
        )[0]
        report["views"][v]["warnings"] = [
            item for item in ratios if not SCALE_LOW <= item["ratio"] <= SCALE_HIGH
        ]
        report["views"][v]["regions"] = {
            region: {
                "samples": sum(
                    row["samples"] for row in data[v] if row["region"] == region
                ),
                "outside": sum(
                    row["outside"] for row in data[v] if row["region"] == region
                ),
            }
            for region in EDGE_WEIGHT
        }
        for line, z in zip(lines, after[v], strict=True):
            curves[line.name] = points(v, line, z)
    payload = {
        "rows": [
            dict(row, xy=line.xy.round(3).tolist())
            for v in INPUTS
            for row, line in zip(data[v], groups[v], strict=True)
        ],
        "warnings": [w for view in report["views"].values() for w in view["warnings"]],
        "center": CENTER.tolist(),
    }
    html = (
        Path(__file__)
        .with_name(TEMPLATE)
        .read_text()
        .replace("__PANEL_DATA__", json.dumps(payload, allow_nan=False))
    )
    folder.mkdir()
    (folder / VIEWER).write_text(html)
    grid(groups, before).save(folder / BEFORE)
    grid(groups, after).save(folder / AFTER)
    profile(groups, data).save(folder / PROFILE)
    np.savez_compressed(folder / TRACES, **curves)
    with (folder / TABLE).open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(data[FRONT][0]))
        writer.writeheader()
        for records in data.values():
            writer.writerows(records)
    (folder / REPORT).write_text(json.dumps(report, indent=2))
    print(report["distanceBefore"], report["distanceAfter"])
    for view, values in report["views"].items():
        print(
            view, {k: x for k, x in values.items() if k not in ("scales", "warnings")}
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    if not overlay.REVISION.fullmatch(args.revision):
        parser.error("검수 번호를 확인하세요.")
    root = head.contract.STUDIO_PROJECT_ROOT / head.PROJECT
    build(root, root / head.REVIEWS / args.revision, args.strict)
