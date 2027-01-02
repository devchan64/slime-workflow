"""r27.28의 최상층과 반대 시점 외곽을 정합한다. 내부 간격은 조절하지 않는다."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion

from scripts import head_locked_spacing as lock

CONTACT = "contact"


p = lock.p
MID = lock.full.MID
SIDE_KEY = "S"
REPORT = "peak.json"
PREVIEW = "peaks.png"
MODES = ("original", "width", "balanced", "height", CONTACT)
TITLES = ("r27.28", "Peak width", "Balanced", "Full height", "First contact")
BLUE = "#439bff"
RED = "#ff665d"
GOLD = "#ffdc66"


def extremes(curves, prefix, axis):
    lines = {k: v for k, v in curves.items() if k.startswith(prefix)}
    peak = max(v[0, axis] for v in lines.values())
    return {k: v for k, v in lines.items() if v[0, axis] == peak}


def ear_peak(curves, depth, mask, helix):
    """가공 반폭의 동률 선 중 이륜 안의 원화 깊이 최고점을 감싼 폐곡선만 채택한다."""
    from skimage.measure import points_in_poly

    valid = mask & np.isfinite(depth)
    if not valid.any():
        raise ValueError("측면 깊이 표본 없음")
    summit = valid & (depth == depth[valid].max())
    if not np.all(helix[summit]):
        raise ValueError("측면 최고점이 귀 영역 밖입니다. 정합을 보류합니다.")
    y, x = np.where(summit)
    candidates = {}
    for name, points in extremes(curves, SIDE_KEY, 0).items():
        path = points[:, [2, 1]]
        if not np.array_equal(path[0], path[-1]):
            continue
        cols, rows = np.rint(path).astype(int).T
        if (
            rows.min() < 0
            or rows.max() >= len(mask)
            or cols.min() < 0
            or cols.max() >= mask.shape[1]
            or not valid[rows, cols].all()
            or not helix[rows, cols].all()
        ):
            continue
        if points_in_poly(np.column_stack((x, y)), path).all():
            candidates[name] = points
    if len(candidates) != 1:
        raise ValueError("귀 최고선이 유일하지 않아 정합을 보류합니다.")
    return next(iter(candidates))


def verify_ear_sources(curves, depth, width, mask, helix):
    """원본 깊이와 가공 반폭에서 최고점을 각각 찾는다. 서로 다르면 고정하지 않는다."""
    selected = ear_peak(curves, depth, mask, helix)
    if ear_peak(curves, width, mask, helix) != selected:
        raise ValueError("깊이와 반폭의 귀 최고선 불일치")

    def summit(field):
        valid = mask & np.isfinite(field)
        y, x = np.where(valid & (field == field[valid].max()))
        return np.column_stack((x, y)).tolist()

    return {
        "selected": selected,
        "excluded": sorted(set(extremes(curves, SIDE_KEY, 0)) - {selected}),
        "depthPeaks": summit(depth),
        "widthPeaks": summit(width),
    }


def inspect_ear(reviews, curves, mask, width):
    with np.load(reviews / p.INPUTS[p.SIDE] / p.head.CACHE) as data:
        return verify_ear_sources(
            curves, data[p.head.DEPTH], width, mask, p.ear.helix()
        )


def select_ear(reviews, curves, mask):
    masks, fields, _ = p.source_masks(reviews.parent, whole=True)
    if not np.array_equal(mask, masks[p.SIDE]):
        raise ValueError("측면 캐시와 실루엣 불일치")
    width = p.head.half_width(mask, fields[p.SIDE], open_row=None)
    return inspect_ear(reviews, curves, mask, width)["selected"]


def span(mask):
    y = np.flatnonzero(mask.any(axis=1))
    return y[0], y[-1]


def half_extent(mask):
    return np.where(mask.any(axis=1), MID - mask.argmax(1), np.nan)


def contact_offsets(front, side, curves, scale, dy):
    """각 최고선이 투영되는 모든 행에서 외곽까지의 부호 있는 최소 여유를 구한다."""
    outer = half_extent(front)
    forward = np.where(
        side.any(axis=1), len(side) - 1 - side[:, ::-1].argmax(1), np.nan
    )
    heights = np.arange(len(side))
    margins = {}
    for key, points in extremes(curves, SIDE_KEY, 0).items():
        rows = (heights >= points[:, 1].min()) & (heights <= points[:, 1].max())
        source = MID + (heights[rows] - dy - MID) / scale
        margins[key] = float(
            np.min(np.interp(source, heights, outer) * scale - points[0, 0])
        )
    for key, points in extremes(curves, lock.FRONT_KEY, 2).items():
        rows = (heights >= points[:, 1].min()) & (heights <= points[:, 1].max())
        margins[key] = float(np.min(forward[rows]) - points[0, 2])
    if not np.isfinite(list(margins.values())).all():
        raise ValueError("최고선과 외곽의 공통 높이를 확인하세요.")
    return margins


def scales(radius, peak, front_half, side_half):
    """폭과 높이 오차를 같은 px 단위로 취급하는 최소제곱 후보도 비교한다."""
    balanced = (radius * peak + front_half * side_half) / (radius**2 + front_half**2)
    return (1.0, peak / radius, balanced, side_half / front_half)


def transform(source, scale, shift):
    output = {}
    for key, points in source.items():
        if key.startswith(lock.FRONT_KEY):
            output[key] = lock.scaled(points, scale, lock.full.CENTER) + shift
        else:
            output[key] = points
    return output


def verify(source, saved, scale, shift):
    expected = transform(source, scale, shift)
    if expected.keys() != saved.keys() or any(
        not np.array_equal(saved[k], v) for k, v in expected.items()
    ):
        raise ValueError("공통 변환 외의 변경")
    local = {
        k: v - shift if k.startswith(lock.FRONT_KEY) else v for k, v in saved.items()
    }
    error = max(
        float(
            abs(
                lock.full.CENTER + (local[k] - lock.full.CENTER) / scale - source[k]
            ).max()
        )
        for k in local
        if k.startswith(lock.FRONT_KEY)
    )
    if error > lock.EPS:
        raise ValueError("역변환 오차 초과")
    return error


def outline(draw, mask, scale, dy, offset, color):
    y, x = np.where(mask & ~binary_erosion(mask))
    xy = np.column_stack(
        ((x - MID) * scale + MID + offset, (y - MID) * scale + MID + dy)
    )
    draw.point(list(map(tuple, xy.round().astype(int))), fill=color)


def plot_case(front, side, curves, scale, shift, title):
    size = len(front)
    image = Image.new("RGB", (2 * size, size + 38), p.DARK)
    draw = ImageDraw.Draw(image)
    outline(draw, front, scale, shift[1], 0, BLUE)
    outline(draw, side, 1, 0, size, RED)
    outline(draw, p.ear.helix(), 1, 0, size, GOLD)
    for points in extremes(curves, SIDE_KEY, 0).values():
        for sign in (-1, 1):
            x = MID + sign * points[0, 0]
            draw.line((x, points[:, 1].min(), x, points[:, 1].max()), fill=RED, width=3)
    nose = np.vstack(list(extremes(curves, lock.FRONT_KEY, 2).values()))
    draw.line(
        (size + nose[0, 2], nose[:, 1].min(), size + nose[0, 2], nose[:, 1].max()),
        fill=BLUE,
        width=3,
    )
    draw.text(
        (12, size + 6),
        f"{title}   scale {scale:.5f}   Y {shift[1]:+.2f}   Z {shift[2]:+.2f}",
        fill="white",
    )
    return image


def run(root, revision):
    reviews = root / p.head.REVIEWS
    if root.name != p.head.PROJECT or not p.overlay.REVISION.fullmatch(revision):
        raise ValueError("프로젝트 또는 검수 번호 오류")
    dest = reviews / revision
    if dest.exists() or dest.is_symlink() or reviews.is_symlink():
        raise ValueError("미사용 검수 위치가 필요합니다.")
    source = reviews / lock.BASE / p.TRACES
    if hashlib.sha256(source.read_bytes()).hexdigest() != lock.SOURCE_SHA:
        raise ValueError("기준본 변경")
    masks, fields, hashes = p.source_masks(root, whole=True)
    if hashes != json.loads((source.parent / p.REPORT).read_text())["cacheHashes"]:
        raise ValueError("캐시 불일치")
    front = masks[p.FRONT] & masks[p.FRONT][:, ::-1]
    side = masks[p.SIDE]
    with np.load(source) as archive:
        original = dict(archive)
    frontal = extremes(original, lock.FRONT_KEY, 2)
    width = p.head.half_width(side, fields[p.SIDE], open_row=None)
    evidence = inspect_ear(reviews, original, side, width)
    selected = evidence["selected"]
    lateral = {selected: original[selected]}
    anchors = {**frontal, **lateral}
    nose = next(iter(frontal.values()))[0, 2]
    ear = next(iter(lateral.values()))[0, 0]
    radius = np.nanmax(half_extent(front))
    tip = np.where(side)[1].max()
    top, bottom = span(front)
    high, low = span(side)
    factors = scales(radius, ear, (bottom - top) / 2, (low - high) / 2)
    factors = (*factors, 1.0)
    sheet = Image.new("RGB", (4 * len(front), 3 * (len(front) + 38)), p.DARK)
    report = {
        "base": lock.BASE,
        "shapeHash": lock.signature(lock.fingerprints(original)),
        "front": list(frontal),
        "side": list(lateral),
        "cacheHashes": hashes,
        "earEvidence": evidence,
        "cases": {},
    }
    with tempfile.TemporaryDirectory(dir=reviews) as tmp:
        folder = Path(tmp)
        for j, (mode, k, label) in enumerate(zip(MODES, factors, TITLES, strict=True)):
            k = float(k)
            dy = (high + low) / 2 - MID - ((top + bottom) / 2 - MID) * k
            dz = tip - MID - (nose - MID) * k
            shift = np.array([0, dy, dz]) if j else np.zeros(3)
            if mode == CONTACT:
                margins = contact_offsets(front, side, anchors, k, dy)
                shift[2] = min(margins[key] for key in frontal)
            curves = transform(original, k, shift)
            active = {key: curves[key] for key in anchors}
            margins = contact_offsets(front, side, active, k, dy)
            path = folder / (mode + ".npz")
            np.savez_compressed(path, **curves)
            with np.load(path) as archive:
                error = verify(original, dict(archive), k, shift)
            image = plot_case(front, side, active, k, shift, label)
            sheet.paste(image, ((j % 2) * image.width, (j // 2) * image.height))
            report["cases"][mode] = {
                "scale": k,
                "shift": shift.tolist(),
                "widthGap": k * radius - ear,
                "noseGap": tip - (MID + (nose - MID) * k + shift[2]),
                "heightGap": k * (bottom - top) - (low - high),
                "inverseError": error,
                "minimumClearance": margins,
            }
        # 여섯 번째 칸은 원화에 있는 기준 위치를 확인하기 위한 캐시 비교다.
        for j, view in enumerate((p.FRONT, p.SIDE)):
            with np.load(reviews / p.INPUTS[view] / p.head.CACHE) as data:
                sheet.paste(
                    Image.fromarray(data["rgb"]),
                    (len(front) * (2 + j), 2 * image.height),
                )
        sheet.save(folder / PREVIEW)
        (folder / REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
        folder.rename(dest)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    print(
        run(
            p.head.contract.STUDIO_PROJECT_ROOT / p.head.PROJECT,
            parser.parse_args().revision,
        )
    )
