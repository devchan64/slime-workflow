"""r27.1 정면 기준 원화와 여섯 측면 실루엣을 고정한 뒤 메시를 비교한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import map_coordinates

from scripts import head_helix_distort as warp

ear = warp.ear
trial = ear.review.trial
ARCHIVE = "registered-ear.npz"
REPORT = "registration.json"
CHART = "registered-ear.png"
GUIDES = "side-guides.png"
VERSION = 4
WINDOW = np.s_[145:285, 100:230]
CROPS = {0: (35, 145), 4: (35, 145), 2: (100, 145)}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identity(root, source):
    inputs = root / trial.INPUTS
    return {
        "version": VERSION,
        "model": digest(source / ear.stage.MODEL),
        "views": digest(inputs / trial.VIEWS),
        "depth": digest(inputs / trial.DEPTH / trial.head_sheet.ARCHIVE),
        "reference": digest(inputs / ear.fresh.REFERENCE),
        "code": [
            digest(Path(module.__file__))
            for module in (ear.mapping, warp, warp.helix, ear, ear.cut)
        ]
        + [digest(Path(__file__))],
    }


def side_guides(field, mask):
    """이륜은 머리 외곽 안에 있으므로 원화 깊이의 방사상 단면에서 독립 추적한다."""
    lines = {}
    for name, (start, stop, index) in warp.PROFILE_LINES.items():
        rows = np.arange(start, stop)
        lines[name] = np.array(
            [(warp.boundaries(mask[row])[index], row) for row in rows]
        )
    radii = warp.helix.trace(field, mask)[:, 0, None]
    x, y = warp.helix.coordinates(radii)
    lines[warp.HELIX] = np.column_stack([x.ravel(), y.ravel()])
    if len(lines) != 6 or any(not np.isfinite(line).all() for line in lines.values()):
        raise ValueError("여섯 측면 실루엣을 확인하세요.")
    return lines


def check_side(coords, field, valid, depth, visible):
    yy, yx = np.gradient(coords[0])
    xy, xx = np.gradient(coords[1])
    minimum = float((yy * xx - yx * xy)[WINDOW].min())
    errors = warp.helix.compare(
        warp.helix.trace(depth, visible), warp.helix.trace(field, valid)
    )
    if not np.isfinite(minimum) or minimum <= 0:
        raise ValueError(f"이륜 매핑 재검토 필요 {minimum}, {errors}")
    return {"minJacobian": minimum, "after": errors}


def build(root, source, out):
    stamp = identity(root, source)
    if stamp["reference"] != ear.fresh.head.REFERENCE_HASH:
        raise ValueError("r27.1 전용 원화를 확인하세요.")
    arrays = reference_arrays(root)
    views = ear.cut.aligned_views(
        json.loads((root / trial.INPUTS / trial.VIEWS).read_text())
    )
    points, faces = warp.rim.read_skin(source)
    stats = {}
    for slot in ear.SLOTS:
        depth, visible = ear.render(points, faces, views, slot)
        coords, field, keep = [
            arrays[f"{key}{slot}"] for key in ("coords", "depth", "mask")
        ]
        if slot == warp.SLOT:
            stats[slot] = check_side(coords, field, keep, depth, visible)
            stats[slot]["linesPx"] = warp.line_errors(
                keep,
                visible,
                warp.helix.trace(field, keep),
                warp.helix.trace(depth, visible),
            )
        else:
            rows = slice(171, 269)
            stats[slot] = {
                "outerMaePx": float(
                    abs(keep.argmax(1)[rows] - visible.argmax(1)[rows]).mean()
                )
            }
        arrays[f"mesh{slot}"] = depth
        arrays[f"visible{slot}"] = visible
    if identity(root, source) != stamp:
        raise ValueError("정합 중 입력이 변경됐습니다.")
    out.mkdir(exist_ok=False)
    np.savez_compressed(out / ARCHIVE, **arrays)
    (out / REPORT).write_text(
        json.dumps(
            {"inputs": stamp, "archive": digest(out / ARCHIVE), "views": stats},
            indent=2,
            allow_nan=False,
        )
    )
    saved = load(root, source, out)
    draw(saved).save(out / CHART)
    draw_guides(saved).save(out / GUIDES)
    print(stats)


def reference_arrays(root):
    """원화만 읽는다. 측면 이륜의 상하 기준 높이는 정면에 대응하고 가로 좌표는 유지한다."""
    arrays = {}
    with np.load(root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE) as data:
        masks = data[trial.head_sheet.MASKS].astype(bool)
        for slot in ear.SLOTS:
            rgb = data[trial.RGB][slot, :, :, :3]
            raw = data[trial.head_sheet.DEPTHS][slot]
            mask = masks[slot]
            if slot == ear.review.REAR:
                raw, mask, rgb = raw[:, ::-1], mask[:, ::-1], rgb[:, ::-1]
            if slot == ear.review.FRONT:
                # 정면은 기준 원화다. 메시의 굴곡이나 가림을 원화에 역으로 전사하지 않는다.
                coords = np.indices(mask.shape, dtype=float)
                keep = mask & np.isfinite(raw)
                field = np.where(keep, raw, 0.0)
            else:
                field, keep, sx, sy, *_ = ear.mapping.remap(masks[0], mask, raw, slot)
                field = np.where(keep, field, 0.0)
                coords = np.stack([sy, sx])
            # RGB의 흰 배경과 경계색은 보존하고 유효 깊이만 등고선에 사용한다.
            color = np.stack(
                [
                    map_coordinates(channel, coords, order=1, mode="nearest")
                    for channel in rgb.transpose(2, 0, 1)
                ],
                axis=-1,
            )
            if slot != ear.review.FRONT:
                color[~masks[0].any(axis=1)] = 255
            if slot == warp.SLOT:
                arrays.update(side_guides(field, keep))
            for key, value in {
                "coords": coords,
                "depth": field,
                "mask": keep,
                "rgb": color.astype("uint8"),
            }.items():
                arrays[f"{key}{slot}"] = value
    return arrays


def load(root, source, out):
    report = json.loads((out / REPORT).read_text())
    if report["inputs"] != identity(root, source) or report["archive"] != digest(
        out / ARCHIVE
    ):
        raise ValueError("기준 메시 또는 정합 캐시 변경")
    with np.load(out / ARCHIVE) as data:
        return dict(data)


def draw_guides(data):
    """턱과 목처럼 가시 경계가 끊기는 구간은 선으로 잇지 않는다."""
    scale = 3
    image = Image.fromarray(data["rgb2"])
    image = image.resize(tuple(scale * n for n in image.size))
    canvas = ImageDraw.Draw(image)
    measured = side_guides(data["mesh2"], data["visible2"])
    for lines, color in ((measured, (0, 138, 188)), (data, (220, 54, 18))):
        for name in (*warp.PROFILE_LINES, warp.HELIX):
            points = lines[name]
            jumps = (
                np.flatnonzero(np.linalg.norm(np.diff(points, axis=0), axis=1) > 5) + 1
            )
            for segment in np.split(points, jumps):
                if len(segment) > 1:
                    canvas.line(
                        [tuple(point) for point in scale * segment + 1],
                        fill=color,
                        width=scale,
                    )
    return image


def draw(data):
    sheet = Image.new("RGB", (4 * 260, 3 * 280))
    for row, slot in enumerate(ear.SLOTS):
        field, depth, mask, visible, rgb = [
            data[f"{key}{slot}"] for key in ("depth", "mesh", "mask", "visible", "rgb")
        ]
        lines = []
        for value, common in ((field, mask), (depth, visible)):
            lo, hi = np.percentile(value[common], [2, 98])
            lines.append(
                warp.side.traces(
                    np.where(common, (value - lo) / (hi - lo), 0), common, 0.04
                )
                > 0
            )
        x, y = CROPS[slot]
        rect = (x * 4, y * 4, (x + 130) * 4, (y + 140) * 4)
        sheet.paste(
            Image.fromarray(rgb).crop((x, y, x + 130, y + 140)).resize((260, 280)),
            (0, row * 280),
        )
        for col in (1, 2, 3):
            canvas = np.full((*lines[0].shape, 3), warp.side.DARK, dtype="uint8")
            if col & 1:
                canvas[lines[0]] = warp.side.GOLD
            if col & 2:
                canvas[lines[1]] = warp.side.CYAN
            if col == 3:
                canvas[lines[0] & lines[1]] = 255
            sheet.paste(
                Image.fromarray(canvas).crop(rect).resize((260, 280)),
                (col * 260, row * 280),
            )
    return sheet


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "out"):
        parser.add_argument(name, type=Path)
    build(**vars(parser.parse_args()))
