"""반대편 원화의 윤곽과 깊이를 대칭 재투영하고 양쪽에서 지지하는 등고선만 추적한다."""

import argparse
import hashlib
import itertools
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion

from scripts.ear_rear_contours import OFFSET, pixels
from scripts.ear_section_trace import REAR_RIM_MARKS, rising_edge
from scripts.review_ear_evidence import DEPTH_HASH, INTERVAL, ORDER
from scripts.review_ear_landmarks import CENTERS, CROP_HALF, CROP_TOP, SIDE_POSTERIOR
from workflow.domains.modeling_studio import depth_contours as dc
from workflow.domains.modeling_studio import surface
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work
from workflow.domains.modeling_studio.ear_seam import SIDES

# r27.1 반대 측면·뒤사선에서 직접 대조한 반전 확대 창의 경계 열. 피부 내부 명암선은 근사치다.
MARKS = {
    2: (SIDE_POSTERIOR, (29, 25, 22, 20, 19, 19, 21, 23, 26, 31)),
    3: (REAR_RIM_MARKS, (97, 87, 85, 82, 82, 83, 87)),
}
SHEET = "paired.png"
REPORT = "paired.json"
INSIDE = "inside"
OUTSIDE = "outside"
HOLD = "hold"
MAX_SPREAD = 6
MARGIN = 1
MAX_STEP = 5
WIDTH = 60
SCALE = 2


def classify(first, second, actual, margin=MARGIN, limit=MAX_SPREAD):
    """원화 사이 구간에 표본화 여유를 더한다. 원화가 크게 다르면 통과도 수정도 보류한다."""
    lo, hi = sorted((first, second))
    if hi - lo > limit:
        return HOLD, None
    error = actual - np.clip(actual, lo - margin, hi + margin)
    return (INSIDE if error == 0 else OUTSIDE), float(error)


def camera(i, views):
    probes = pixels(np.vstack([np.zeros(3), np.eye(3)]), i, views[i])
    return probes[0], (probes[1:] - probes[0]).T


def mirror(samples, source, target):
    a, A = source
    b, B = target
    world = (samples - a) @ np.linalg.inv(A).T
    return (world * surface.REFLECTION) @ B.T + b


def crossings(depth, interval=INTERVAL):
    """외곽에서 안쪽으로 진행한다. 가림이나 깊이 단절을 건너뛰지 않는다."""
    result = []
    for i, (a, b) in enumerate(itertools.pairwise(depth)):
        if not np.isfinite([a, b]).all() or abs(b - a) > MAX_STEP:
            break
        if a == b:
            continue
        sign = 1 if b > a else -1
        for level in range(
            int(np.floor(a / interval)), int(np.floor(b / interval)), sign
        ):
            value = (level + (sign > 0)) * interval
            if value == a and i == 0:
                continue
            result.append((int(value), sign, float(i + (value - a) / (b - a))))
    return result


def trace(fields):
    paths = [crossings(d) for d in fields]
    pairs = []
    for left, right, mesh in zip(*paths):
        if not left[:2] == right[:2] == mesh[:2]:
            break
        status, error = classify(left[2], right[2], mesh[2])
        if status == HOLD:
            break
        pairs.append(
            {
                "levelMm": left[0],
                "direction": left[1],
                "offsetPx": [left[2], right[2], mesh[2]],
                "errorPx": error,
            }
        )
    return pairs, [len(p) for p in paths]


def frame(mesh, i, views, relative, mask):
    p, f, start = mesh
    depth, cover, ids, _weights = dc.rasterize(p, f, i, views[i])
    ear = np.zeros_like(cover)
    ear[cover] = ids[:, 0] >= start
    crop = slice(OFFSET, OFFSET + trial.head_sheet.SIZE)
    d = depth[crop]
    valid = binary_erosion(
        cover[crop] & mask & ~ear[crop] & np.isfinite(relative), iterations=4
    )
    scale, bias = dc.fit_relative_depth(relative, d, valid)
    return d, ear[crop], np.where(mask, relative * scale + bias, np.nan), cover[crop]


def anchors(i, ref, other, cam, opp):
    if i in MARKS:
        marks, cols = MARKS[i]
        left = CENTERS[i] - CROP_HALF
        right = CENTERS[-i % 8] + CROP_HALF - 1
        for row, x, *_ in marks:
            y = CROP_TOP + row
            oy = round(mirror(np.array([left + x, y, ref[y, left + x]]), cam, opp)[1])
            col = np.interp(oy - CROP_TOP, [m[0] for m in marks], cols)
            yield y, left + x, right - round(col), oy
        return
    direction = -1 if i == 4 else 1
    for y in range(175, 251):
        x = np.flatnonzero(np.isfinite(ref[y]))[::direction]
        if not len(x):
            continue
        oy = round(mirror(np.array([x[0], y, ref[y, x[0]]]), cam, opp)[1])
        if not 0 <= oy < len(other):
            continue
        ox = np.flatnonzero(np.isfinite(other[oy]))[::-direction]
        if len(ox):
            yield y, int(x[0]), int(ox[0]), oy


def sample_line(field, y, x, direction):
    cols = x + direction * np.arange(WIDTH)
    return field[y, cols]


def compare(i, frames, views):
    other = -i % 8
    cam, opp = camera(i, views), camera(other, views)
    d, ear, ref, cover = frames[i]
    opposite = frames[other][2]
    direction = -1 if i == 4 else 1
    center = ORDER[i]
    rows = []
    for y, x, ox, oy in anchors(i, ref, opposite, cam, opp):
        cols = np.flatnonzero(ear[y] & (abs(np.arange(len(ear)) - center) < CROP_HALF))[
            ::direction
        ]
        line = sample_line(opposite, oy, ox, -direction)
        actual = int(cols[0]) if len(cols) else None
        if i in MARKS:
            start = center - CROP_HALF
            band = slice(start, center if i == 2 else center + CROP_HALF)
            edge = rising_edge(d[y, band], cover[y, band])
            actual = start + edge[0] if edge else None
        elif actual is not None and cover[y, actual - direction]:
            actual = None
        if actual is None or not ear[y, actual] or not np.isfinite(line[0]):
            rows.append({"y": y, "state": HOLD, "pairs": [], "x": None})
            continue
        points = mirror(
            np.column_stack(
                [ox - direction * np.arange(WIDTH), np.full(WIDTH, oy), line]
            ),
            opp,
            cam,
        )
        mirrored = float(points[0, 0])
        state, error = classify(x, mirrored, actual)
        row = {
            "y": y,
            "x": [x, mirrored, actual],
            "oppositeXY": [ox, oy],
            "state": state,
            "errorPx": error,
            "pairs": [],
        }
        rows.append(row)
        if state != INSIDE:
            continue
        span = direction * (points[:, 0] - mirrored)
        cuts = np.flatnonzero(
            (abs(np.diff(line, prepend=line[0])) > MAX_STEP)
            | ~np.isfinite(span)
            | (np.diff(span, prepend=-1) <= 0)
        )
        end = int(cuts[0]) if len(cuts) else WIDTH
        if end < 2:
            continue
        mapped = np.interp(np.arange(WIDTH), span[:end], points[:end, 2], right=np.nan)
        values = sample_line(ref, y, x, direction)
        model = sample_line(np.where(ear, d, np.nan), y, actual, direction)
        # 외곽 두 픽셀은 배경과 혼합되기 쉽다. 첫 안정 표본을 공통 영점으로 쓴다.
        raw = np.stack([values, mapped, model])
        if (
            not np.isfinite(raw[:, :3]).all()
            or (abs(np.diff(raw[:, :3])) > MAX_STEP).any()
        ):
            continue
        fields = raw[:, 2:]
        if not np.isfinite(fields[:, 0]).all():
            continue
        pairs, counts = trace(fields - fields[:, :1])
        row.update(pairs=pairs, counts=counts, originMm=fields[:, 0].tolist())
        for pair in pairs:
            pair["offsetPx"] = [v + 2 for v in pair["offsetPx"]]
    return rows


def draw(rgb, slot, rows):
    left = ORDER[slot] - CROP_HALF
    tile = rgb[CROP_TOP : CROP_TOP + 160, left : left + 2 * CROP_HALF]
    canvas = Image.fromarray(np.hstack([tile, tile // 3, tile // 3])).resize(
        (6 * CROP_HALF * SCALE, 160 * SCALE)
    )
    pen = ImageDraw.Draw(canvas)
    direction = -1 if slot == 4 else 1
    for row in rows:
        y = (row["y"] - CROP_TOP) * SCALE
        if row["x"] is None:
            continue
        xs = [(x - left + 2 * CROP_HALF) * SCALE for x in row["x"]]
        pen.line((xs[0], y, xs[1], y), fill="#8195ab")
        for x, color in zip(xs, ["#00ebff", "#ef91ff", "#ffbe49"], strict=True):
            pen.line((x, y, x, y + 1), fill=color)
        x = xs[2] + 2 * CROP_HALF * SCALE
        pen.line(
            (x, y, x + 4 * direction, y),
            fill={INSIDE: "#5beca0", OUTSIDE: "#ff5656", HOLD: "#c9b2f7"}[row["state"]],
        )
        for pair in row["pairs"]:
            v = x + direction * pair["offsetPx"][2] * SCALE
            pen.line((v, y, v, y + 1), fill="#ffe685" if pair["errorPx"] else "#62ffd2")
    return np.asarray(canvas)


JOIN_SHEET = "front-back.png"
INSET = 2
BAND = 18


def reproject(points, source, target):
    """같은 귀를 반대 카메라로 옮긴다. 카메라 자체에 좌우와 깊이 반전이 포함된다."""
    a, A = source
    b, B = target
    return (points - a) @ np.linalg.inv(A).T @ B.T + b


def thickness_check(rows):
    """외곽 2px에서 계산한 일괄 보정량을 안쪽 표본에 적용해 깊이 역전을 검사한다."""
    edge = [
        r["samples"][0]
        for r in rows
        if r["samples"] and r["samples"][0]["meshMm"] is not None
    ]
    if not edge:
        return None
    offset = float(np.median([s["estimatedMm"] - s["meshMm"] for s in edge]))
    inner = [s for r in rows for s in r["samples"][1:] if s["meshMm"] is not None]
    return {
        "edgeSamples": len(edge),
        "estimatedMedianMm": float(np.median([s["estimatedMm"] for s in edge])),
        "meshMedianMm": float(np.median([s["meshMm"] for s in edge])),
        "offsetMm": offset,
        "innerSamples": len(inner),
        "reversedAfterOffset": sum(s["estimatedMm"] <= offset for s in inner),
    }


def front_back(frames, views, out):
    """원화의 두 외곽 중점을 임시 접선으로 삼고 안쪽의 깊이 순서를 별도로 확인한다."""
    front, back = camera(0, views), camera(4, views)
    fd, fe, f, _ = frames[0]
    bd, be, b, _ = frames[4]
    rows = []
    canvas = Image.new("RGB", (480, 320), "#142134")
    pen = ImageDraw.Draw(canvas)
    for y in range(175, 251):
        if not np.isfinite(f[y]).any():
            continue
        x = int(np.flatnonzero(np.isfinite(f[y]))[0])
        by = round(reproject(np.array([x, y, f[y, x]]), front, back)[1])
        if not 0 <= by < len(b) or not np.isfinite(b[by]).any():
            continue
        bx = int(np.flatnonzero(np.isfinite(b[by]))[-1])
        rear = reproject(np.array([bx, by, b[by, bx]]), back, front)
        delta = float(rear[0] - x)
        mid = x + delta / 2
        row = {
            "y": y,
            "frontX": x,
            "backXY": [bx, by],
            "gapPx": delta,
            "midX": mid,
            "samples": [],
        }
        rows.append(row)
        v = (y - 173) * 4
        for pos, c in [(x, "cyan"), (rear[0], "magenta")]:
            u = (pos - 40) * 4
            pen.rectangle((u, v, u + 2, v + 2), fill=c)
        if abs(delta) > MAX_SPREAD:
            continue
        for k in range(INSET, BAND + 1):
            fx = x + k
            rx = bx - round(k * abs(back[1][0, 0] / front[1][0, 0]))
            if not (fe[y, fx] and be[by, rx]):
                break
            if not np.isfinite([f[y, fx], b[by, rx]]).all():
                break
            z = reproject(np.array([rx, by, b[by, rx]]), back, front)[2]
            thickness = float(f[y, fx] - z)
            # 메시 두께는 보정 이동 없이 동일 광선을 사용한다.
            mx = round(mid + k)
            other = round(reproject(np.array([mx, y, 0]), front, back)[0])
            actual = None
            if fe[y, mx] and be[by, other]:
                actual = float(
                    fd[y, mx]
                    - reproject(np.array([other, by, bd[by, other]]), back, front)[2]
                )
            row["samples"].append(
                {
                    "insetPx": k,
                    "frontMm": float(f[y, fx]),
                    "backMm": float(z),
                    "estimatedMm": thickness,
                    "meshMm": actual,
                }
            )
            for j, height in enumerate([f[y, fx], z]):
                u = 200 + j * 140 + k * 7
                shade = int(np.clip(120 + 6 * (height + j * 27), 30, 220))
                pen.rectangle(
                    (u, v, u + 6, v + 3),
                    fill=(35, shade, shade) if thickness > 0 else "red",
                )
        for j, key in enumerate(("frontMm", "backMm")):
            path = crossings(np.array([s[key] for s in row["samples"]]))
            row[key + "Contours"] = [
                {"levelMm": h, "insetPx": t + INSET} for h, _, t in path
            ]
            for _, _, t in path:
                u = 200 + j * 140 + (t + INSET) * 7
                pen.line((u, v, u, v + 3), fill="#ffe799")
    if not rows:
        raise ValueError("앞뒤 공통 실루엣이 없습니다.")
    canvas.save(out / JOIN_SHEET)
    gaps = np.abs([r["gapPx"] for r in rows])
    samples = [s for r in rows for s in r["samples"]]
    stats = {
        "rows": len(rows),
        "within": int(sum(gaps <= MAX_SPREAD)),
        "medianPx": float(np.median(gaps)),
        "maxPx": float(max(gaps)),
        "supported": sum(bool(r["samples"]) for r in rows),
        "samples": len(samples),
        "reversed": sum(s["estimatedMm"] <= 0 for s in samples),
    }
    stats["offsetTest"] = thickness_check(rows)
    print(stats)
    return {"stats": stats, "rows": rows}


def paired_mesh(blob):
    model = trial.surface.parse_binary_model(blob, readonly=True)
    parts = list(model.collect_mesh_parts())
    if [node for node, *_ in parts[-2:]] != [
        model.names.get(n) for n in SIDES.values()
    ]:
        raise ValueError("분리 귀가 필요합니다.")
    p, f, _ = trial.assembled(blob)
    return p, f, len(p) - sum(len(part[2]) for part in parts[-2:])


def regression(before, after):
    """누락과 개별 높이의 악화를 평균으로 상쇄하지 않는다."""
    index = {row["y"]: row for row in after}
    lost = []
    drift = []
    worse = []
    missing = []
    for row in before:
        y = row["y"]
        new = index.get(y)
        if row["state"] == HOLD:
            continue
        if new is None or new["state"] == HOLD:
            missing.append(y)
            continue
        if abs(new["errorPx"]) > abs(row["errorPx"]) + 1e-6:
            worse.append(y)
        for i, pair in enumerate(row["pairs"]):
            if i >= len(new["pairs"]) or any(
                new["pairs"][i][k] != pair[k] for k in ("levelMm", "direction")
            ):
                lost.append(y)
                break
            if (
                abs(new["pairs"][i]["errorPx"]) > abs(pair["errorPx"]) + 1e-6
                and y not in drift
            ):
                drift.append(y)
    return {
        "missing": missing,
        "worse": worse,
        "lostContours": lost,
        "worseContours": drift,
    }


def run(root, key, out, candidate=None):
    item = work.entries(root)[key]
    blob = work.read_asset(root, item, work.MODEL)
    mesh = paired_mesh(blob)
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    archive = inputs / trial.DEPTH / trial.head_sheet.ARCHIVE
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DEPTH_HASH or [
        v[trial.SLOT] for v in views
    ] != list(range(8)):
        raise ValueError("원화 깊이와 카메라를 확인하세요.")
    with np.load(archive) as data:
        masks, depth, rgb = (
            data[trial.MASK].astype(bool),
            data[trial.DEPTH],
            data[trial.RGB],
        )
    frames = [frame(mesh, i, views, depth[i], masks[i]) for i in range(8)]
    reference = frames
    original_hash = hashlib.sha256(blob).hexdigest()
    if candidate is not None:
        blob = candidate.read_bytes()
        edited = paired_mesh(blob)
        frames = []
        for i in range(8):
            d, ear, _, cover = frame(edited, i, views, depth[i], masks[i])
            frames.append((d, ear, reference[i][2], cover))
    out.mkdir(exist_ok=False)
    seam = front_back(frames, views, out)
    reports = []
    panels = []
    for i in ORDER:
        rows = compare(i, frames, views)
        counts = {
            s: sum(row["state"] == s for row in rows) for s in (INSIDE, OUTSIDE, HOLD)
        }
        errors = [abs(row["errorPx"]) for row in rows if row["errorPx"] is not None]
        counts.update(
            measured=len(errors),
            meanExcessPx=float(np.mean(errors)) if errors else None,
            maxExcessPx=max(errors, default=None),
        )
        counts.update(pairs=sum(len(row["pairs"]) for row in rows))
        changes = regression(compare(i, reference, views), rows) if candidate else {}
        print(i, counts, changes)
        reports.append(
            {"slot": i, "counts": counts, "rows": rows, "regression": changes}
        )
        panels.append(draw(rgb[i], i, rows))
    Image.fromarray(np.vstack(panels)).save(out / SHEET)
    (out / REPORT).write_text(
        json.dumps(
            {
                "frontBack": seam,
                "calibrationHash": original_hash,
                "sourceHash": hashlib.sha256(blob).hexdigest(),
                "views": views,
                "marginPx": MARGIN,
                "maxSpreadPx": MAX_SPREAD,
                "intervalMm": INTERVAL,
                "reports": reports,
            },
            indent=2,
            allow_nan=False,
        )
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("key")
    parser.add_argument("out", type=Path)
    parser.add_argument("--candidate", type=Path)
    args = parser.parse_args()
    run(args.root.resolve(), args.key, args.out, args.candidate)
