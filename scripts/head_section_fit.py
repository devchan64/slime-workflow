"""독립 면적 단면을 복원하고 정면 깊이와 측면 반폭을 수평 단면에서 대조한다."""

import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion, gaussian_filter

from scripts import head_area_panels as a
from scripts import head_ear_panels as p
from scripts import head_full_panels as full
from scripts import head_panel_reach as r

BASE = "r27.50"
HULL = "hull.npz"
SLICES = "sections.png"
ROWS_TOKEN = "const rows="
DEFAULT_ROWS = (36, 52, 82, 114, 175, 195, 212, 232)
GAINS = (0.15, 0.30, 0.45, 0.60, 0.75)
ZONES = (r.CROWN, r.BROW, r.EAR, "cheek")
MID = full.MID


def hull_row(front, side, y):
    """행렬의 행은 앞뒤 깊이, 열은 정면의 가로 위치다."""
    return side[y, :, None] & front[y, None, :]


def restore(folder, shape):
    text = (folder / p.VIEWER).read_text()
    rows, _ = json.JSONDecoder().raw_decode(text.split(ROWS_TOKEN, 1)[1])
    fields = [np.zeros(shape), np.zeros(shape)]
    levels = [set(), set()]
    with np.load(folder / a.AREAS, allow_pickle=False) as packed:
        for item in rows:
            if item["height"] < 0:
                continue
            axis = 0 if item["id"].startswith("F") else 1
            h, w = item["shape"]
            x, y = item["origin"]
            cells = np.unpackbits(packed[item["mask"]], axis=1, count=w).astype(bool)
            if cells.shape != (h, w) or int(cells.sum()) != item["pixels"]:
                raise ValueError("단면 마스크 불일치")
            dst = fields[axis][y : y + h, x : x + w]
            dst[cells] = np.maximum(dst[cells], item["height"])
            levels[axis].add(item["height"])
    return fields, [np.array(sorted(v)) for v in levels]


def reverse_depth(depth, front):
    """정면 단면이 각 깊이까지 도달한 가장 바깥쪽 좌우 거리를 구한다."""
    width = np.zeros_like(depth)
    y, x = np.nonzero(front)
    np.maximum.at(width, (y, np.floor(depth[y, x]).astype(int)), abs(x - MID))
    return np.maximum.accumulate(width[:, ::-1], axis=1)[:, ::-1]


def regions():
    ear = r.regions(r.Y, r.X - MID) == r.EAR
    cheek = (r.Y >= 155) & (r.Y <= 251) & (abs(r.X - MID) >= 48) & ~ear
    return (r.Y < 60, (r.Y >= 60) & (r.Y < 155), ear, cheek)


def weights(front, side):
    # 측면 귀와 광대의 교차 구역은 이륜 중심에서 멀어질수록 광대에 배분한다.
    ear = p.head.ear_weight(r.X, r.Y)
    band = (r.Y >= 162) & (r.Y <= 263)
    lateral = (r.Y >= 155) & (r.Y <= 251) & (r.X >= 200)
    sw = (r.Y < 60, (r.Y >= 60) & (r.Y < 155), band * ear, lateral * (1 - ear))
    return [(q & front, w * side) for q, w in zip(regions(), sw, strict=True)]


def snap(field, levels):
    bounds = (levels[:-1] + levels[1:]) / 2
    return levels[np.searchsorted(bounds, field)]


def adjust(original, levels, front, side, gain):
    depth, width = [f.copy() for f in original]
    zones = weights(front, side)
    for stage in (zones[:2], zones[2:]):
        target = full.overlap(width, side)
        inverse = reverse_depth(depth, front)
        df = np.where(np.isfinite(target), target - depth, 0)
        dw = np.where((inverse > 0) & side, inverse - width, 0)
        # 정면에서 볼 수 없는 뒤쪽으로 전면 폭을 연장하지 않는다.
        dw *= np.clip((r.X - 130) / 65, 0, 1)
        for q, w in stage:
            depth += q * gain * gaussian_filter(np.clip(df, -35, 35), 1.4)
            width += w * gain * gaussian_filter(np.clip(dw, -14, 14), 1.4)
    return snap(depth, levels[0]) * front, snap(width, levels[1]) * side


def measure(fields, front, side):
    depth, width = fields
    target = full.overlap(width, side)
    inverse = reverse_depth(depth, front)
    report = {}
    for key, (q, w) in zip(ZONES, weights(front, side), strict=True):
        valid = q & np.isfinite(target)
        lateral = (w >= 0.5) & (r.X >= 160) & (inverse > 0)
        report[key] = {
            "depth": float(abs(target[valid] - depth[valid]).mean()),
            "missing": int((q & ~valid).sum()),
            "width": float(abs(inverse[lateral] - width[lateral]).mean()),
            "widthCount": int(lateral.sum()),
        }
    return report


def cut(fields, front, side, y):
    hull = hull_row(front, side, y)
    depth, width = fields
    return (
        hull,
        hull & (np.arange(len(front))[:, None] <= depth[y]),
        hull & (abs(np.arange(len(front)) - MID)[None, :] <= width[y, :, None]),
    )


def sheet(before, after, front, side, rows):
    n = len(front)
    out = Image.new("RGB", (2 * n, n * len(rows)), p.DARK)
    scores = []
    for i, y in enumerate(rows):
        record = {"y": y}
        for j, (key, fields) in enumerate((("before", before), ("after", after))):
            hull, f, s = cut(fields, front, side, y)
            # 뒤통수는 정면에서 관측되지 않아 전방 절반만 정합률에 사용한다.
            window = slice(n // 2, None)
            record[key] = float((f & s)[window].sum() / max(1, (f | s)[window].sum()))
            tile = np.full((n, n, 3), p.DARK, np.uint8)
            for m, color in (
                (hull, (136, 148, 161)),
                (f, p.COLORS[p.FRONT]),
                (s, p.COLORS[p.SIDE]),
            ):
                tile[m & ~binary_erosion(m)] = color
            tile[(f & ~binary_erosion(f)) & (s & ~binary_erosion(s))] = p.GOLD
            img = Image.fromarray(tile)
            ImageDraw.Draw(img).text(
                (8, 6), f"Y {y}   {key}   {record[key]:.1%}", fill="white"
            )
            out.paste(img, (n * j, n * i))
        scores.append(record)
    return out, scores


def project_sections(field, mask, levels, view, other):
    """각 층에서 두 투영 마스크를 모두 적용한 뒤 연결 면적을 다시 분리한다."""
    rows = []
    packed = {}
    lines = []
    clipped = 0
    for height in levels:
        axis = height if view == p.FRONT else MID - height
        allowed = other[:, abs(np.arange(len(mask)) - axis) <= 0.5].any(1)
        clipped += int(((field >= height) & mask & ~allowed[:, None]).sum())
        group, bits, paths = a.sections(
            field, mask & allowed[:, None], [height], view, offset=len(rows)
        )
        rows.extend(group)
        packed.update(bits)
        lines.extend(paths)
    return rows, packed, lines, clipped


def visible(rows, packed, shape):
    fields = [np.zeros(shape), np.zeros(shape)]
    for item in rows:
        if item["height"] < 0:
            continue
        h, w = item["shape"]
        x, y = item["origin"]
        cross = fields[0 if item["id"].startswith("F") else 1][y : y + h, x : x + w]
        cells = np.unpackbits(packed[item["mask"]], axis=1, count=w).astype(bool)
        cross[cells] = np.maximum(cross[cells], item["height"])
    return fields


def run(root, payload):
    rev = payload.get("revision")
    trial = payload.get("trial")
    rows = payload.get("rows", list(DEFAULT_ROWS))
    if (
        not isinstance(rev, str)
        or not p.overlay.REVISION.fullmatch(rev)
        or payload.get("base") != BASE
        or type(trial) != int
        or not 1 <= trial <= 5
    ):
        raise ValueError("r27.50과 새 검수 번호, 1~5회 조건을 지정하세요.")
    if (
        not isinstance(rows, list)
        or not 1 <= len(rows) <= 16
        or any(type(y) != int or not 0 <= y < p.head.SIZE for y in rows)
    ):
        raise ValueError("절단 높이는 화면 안의 정수로 최대 16개입니다.")
    reviews = root / p.head.REVIEWS
    source = reviews / BASE
    dest = reviews / rev
    if (
        root.name != p.head.PROJECT
        or dest.exists()
        or dest.is_symlink()
        or any(
            d.is_symlink()
            or any(
                (d / name).is_symlink()
                for name in (p.VIEWER, a.AREAS, p.REPORT, p.head.CACHE)
            )
            for d in [reviews, source, *(reviews / x for x in p.INPUTS.values())]
        )
    ):
        raise ValueError("검수 위치 오류")
    m, _, hashes = p.source_masks(root, whole=True)
    if hashes != json.loads((source / p.REPORT).read_text())["cacheHashes"]:
        raise ValueError("캐시 불일치")
    front = m[p.FRONT] & m[p.FRONT][:, ::-1]
    side = m[p.SIDE]
    original, levels = restore(source, front.shape)
    gain = GAINS[trial - 1]
    fitted = adjust(original, levels, front, side, gain)
    fr, fp, fl, fc = project_sections(fitted[0], front, levels[0], p.FRONT, side)
    sr, sp, sl, sc = project_sections(fitted[1], side, levels[1], p.SIDE, front)
    sections = fr + sr
    bits = {**fp, **sp}
    actual = visible(sections, bits, front.shape)
    image, scores = sheet(original, actual, front, side, rows)
    report = {
        "base": BASE,
        "revision": rev,
        "trial": trial,
        "gain": gain,
        "cacheHashes": hashes,
        "before": measure(original, front, side),
        "unclipped": measure(fitted, front, side),
        "after": measure(actual, front, side),
        "cuts": scores,
        "trimmed": [fc, sc],
        "areas": len(sections),
    }
    with tempfile.TemporaryDirectory(dir=reviews) as tmp:
        folder = Path(tmp)
        report["audit"] = a.audit(sections, bits, front, side, folder)
        np.savez_compressed(
            folder / HULL, front=front, side=side, depth=actual[0], width=actual[1]
        )
        np.savez_compressed(folder / a.AREAS, **bits)
        image.save(folder / SLICES)
        a.plot(fl, sl).save(folder / p.AFTER)
        a.plot(fl, sl, True).save(folder / a.PROFILES)
        html = (
            Path(a.__file__)
            .with_name(a.TEMPLATE)
            .read_text()
            .replace("__DATA__", json.dumps(sections, separators=(",", ":")))
        )
        (folder / p.VIEWER).write_text(html)
        (folder / p.REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
        folder.rename(dest)
    return report
