"""절개 경계와 원화의 측면 상대 깊이, 8방향 실루엣 허용 범위를 대조한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion, map_coordinates

from scripts.ear_root_sections import OFFSET, pixels, sections, support
from scripts.ear_section_probe import sweep
from workflow.domains.modeling_studio import depth_contours as dc
from workflow.domains.modeling_studio import head_sheet, surface
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work

SIDE = 6
HEIGHTS = np.arange(858, 769, -0.5)
BACK = np.arange(-18, 61, 0.5)
WIDTHS = np.arange(50, 111, 0.5)
STRIP_REPORT = "strip.json"
STRIP_OPTION = "--strip"
PROBES = "probes.json"
SECTIONS = "sections.json"
DEPTH = "depth"
PANEL = "root.png"
DATA = "root.npz"
SCALE = 4


def measure(root, key, *, strip=False):
    blob = work.read_asset(root, work.entries(root)[key], work.MODEL)
    points, faces, _ = trial.assembled(blob)
    edges, counts, _ = surface.edge_table(faces)
    boundary = edges[(counts == 1) & (points[edges, 0] > 0).all(1)]
    if not len(boundary):
        raise ValueError("열린 귀 절개선이 필요합니다.")
    inputs = root / trial.INPUTS
    views = json.loads((inputs / trial.VIEWS).read_text())
    with np.load(inputs / trial.DEPTH / head_sheet.ARCHIVE) as data:
        masks = data[trial.MASK].astype(bool)
        relative = data[DEPTH][SIDE]
        rgb = data[trial.RGB][SIDE]
    depth, visible, *_ = dc.rasterize(points, faces, SIDE, views[SIDE])
    crop = slice(OFFSET, OFFSET + head_sheet.SIZE)
    fixed = binary_erosion(masks[SIDE] & visible[crop], iterations=3)
    corners = pixels(np.array([[70, 865, 25], [70, 763, -68]]), SIDE, views[SIDE])
    lo, hi = (
        np.floor(corners[:, :2].min(0)).astype(int),
        np.ceil(corners[:, :2].max(0)).astype(int),
    )
    fixed[lo[1] : hi[1] + 1, lo[0] : hi[0] + 1] = False
    scale, bias = dc.fit_relative_depth(relative, depth[crop], fixed)
    y, b = np.meshgrid(HEIGHTS, BACK, indexing="ij")
    base = np.column_stack([np.zeros(y.size), y.ravel(), -b.ravel()])
    origin = pixels(base, SIDE, views[SIDE])
    unit = pixels(base + [1, 0, 0], SIDE, views[SIDE]) - origin
    if np.min(unit[:, 2]) < 0.99:
        raise ValueError("측면 카메라 방향을 확인하세요.")
    coords = origin[:, 1::-1].T
    target = map_coordinates(relative.astype(float) * scale + bias, coords, order=1)
    estimate = (target - origin[:, 2]) / unit[:, 2]
    valid = map_coordinates(masks[SIDE].astype(float), coords, order=1) >= 1
    estimate[~valid] = np.nan
    limits = np.full((2, len(base)), np.nan)
    for group in np.array_split(WIDTHS, 16):
        grid = base[:, None, :] + group[None, :, None] * [1, 0, 0]
        votes = support(grid.reshape(-1, 3), views, masks).reshape(len(base), -1)
        for k, threshold in enumerate((8, 7)):
            limits[k] = np.fmax(
                limits[k], np.where(votes >= threshold, group, -np.inf).max(1)
            )
    limits[~np.isfinite(limits)] = np.nan
    rows = sections(points[boundary] * 1000, views, masks)
    result = {
        "sections": rows,
        "probes": sweep(rows, points, faces, views, masks),
        "estimate": estimate.reshape(y.shape),
        "strict": limits[0].reshape(y.shape),
        "relaxed": limits[1].reshape(y.shape),
        "rim": points[boundary] * 1000,
        "rgb": rgb[
            np.rint(coords[0]).astype(int), np.rint(coords[1]).astype(int)
        ].reshape(*y.shape, 3),
        "height": HEIGHTS,
        "back": BACK,
    }

    if strip:
        from scripts.ear_root_strip import evaluate

        result["stripReport"], result["stripGrid"], result["stripIds"] = evaluate(
            points, faces, rows, views, masks
        )
    return result


def panel(data):
    tiles = []
    for title, field in [
        ("Side reference", None),
        ("AI depth / 2 mm", data["estimate"]),
        ("8 views / upper limit", data["strict"]),
        ("7+ views / upper limit", data["relaxed"]),
    ]:
        rgb = data["rgb"].copy()
        if field is not None:
            valid = np.isfinite(field)
            rgb[:] = (20, 30, 41)
            rgb[valid] = (41, 65, 86)
            rgb[dc.contour_lines(np.nan_to_num(field), valid, 2)] = (112, 216, 245)
        w, h = len(BACK) * SCALE, len(HEIGHTS) * SCALE
        tile = Image.new("RGB", (w, h + 32), (20, 30, 41))
        tile.paste(
            Image.fromarray(rgb).resize((w, h), Image.Resampling.NEAREST), (0, 32)
        )
        draw = ImageDraw.Draw(tile)
        draw.text((12, 8), title, fill="white")
        for edge in data["rim"]:
            draw.line(
                [
                    ((-z - BACK[0]) * 2 * SCALE, (HEIGHTS[0] - y) * 2 * SCALE + 32)
                    for _, y, z in edge
                ],
                fill=(255, 141, 24),
                width=3,
            )
        tiles.append(np.asarray(tile))
    return Image.fromarray(np.hstack(tiles))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("key")
    parser.add_argument("output", type=Path)
    parser.add_argument(
        STRIP_OPTION,
        action="store_true",
        help="절개선 후연의 시험 곡면과 8방향 검사를 추가한다.",
    )
    args = parser.parse_args()
    result = measure(args.root.resolve(), args.key, strip=args.strip)
    rows = result.pop("sections")
    args.output.mkdir(exist_ok=False, parents=True)
    (args.output / SECTIONS).write_text(json.dumps(rows, indent=2, allow_nan=False))
    (args.output / PROBES).write_text(
        json.dumps(result.pop("probes"), indent=2, allow_nan=False)
    )
    if args.strip:
        (args.output / STRIP_REPORT).write_text(
            json.dumps(result.pop("stripReport"), indent=2, allow_nan=False)
        )
    np.savez_compressed(args.output / DATA, **result)
    panel(result).save(args.output / PANEL)
