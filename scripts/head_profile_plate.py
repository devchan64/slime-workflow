"""동일한 측면 정합과 깊이 척도로 원화·수정 전·후의 등고선과 단면을 검수한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import gaussian_filter, map_coordinates

from scripts import head_helix_distort as warp
from scripts import head_profile_smooth as smooth
from scripts.head_profile_fit import ear

CHART = "profile-lines.png"
REPORT = "sections.json"
SIZE = 414


def mandible_sections(fields, common):
    """표시된 경계 양옆 5px에서 전체 두상 정규화 깊이의 차이를 잰다."""
    line = smooth.MANDIBLE_LINE
    tangent = np.gradient(line, axis=0)
    normal = tangent[:, ::-1] * [1, -1] / np.linalg.norm(tangent, axis=1)[:, None]
    grid = (
        line[:, None, :] + normal[:, None, :] * np.arange(-5, 6)[None, :, None]
    ).transpose(2, 0, 1)[::-1]
    support = common & np.logical_and.reduce([np.isfinite(field) for field in fields])
    valid = (map_coordinates(support.astype(float), grid, order=1) > 0.999).all(axis=1)
    if not valid.any():
        raise ValueError("하악 경계 단면이 누락됐습니다.")
    samples = [map_coordinates(field, grid[:, valid], order=1) for field in fields]
    contrast = np.array([v[:, -1] - v[:, 0] for v in samples])
    return [
        {
            "pointsXY": line[valid].tolist(),
            "missingXY": line[~valid].tolist(),
            "completeCoverage": bool(valid.all()),
            "signedError": (v - contrast[0]).tolist(),
            "worstXY": line[valid][np.argmax(abs(v - contrast[0]))].tolist(),
            "maxError": float(np.max(abs(v - contrast[0]))),
            "reversedXY": line[valid][v * contrast[0] < 0].tolist(),
            "reference": contrast[0].tolist(),
            "model": v.tolist(),
            "mae": float(np.mean(abs(v - contrast[0]))),
        }
        for v in contrast[1:]
    ]


def bend(depth):
    """측면의 수직 단면에서 깊이의 이차 차분 절댓값을 비교한다."""
    return {
        name: float(
            np.percentile(
                abs(
                    np.diff(gaussian_filter(depth[region], 2), n=2, axis=0)[4:-4, 5:-5]
                ),
                95,
            )
        )
        for name, region in smooth.ZONES.items()
    }


LOWER_CHART = "jaw-neck.png"
LOWER_REPORT = "jaw-neck.json"
WINDOWS = (
    (ear.review.SIDE, 144, 222, 196, 160, 0.024),
    (ear.review.FRONT, 129, 290, 156, 102, 0.016),
)


NECK_COLUMNS = (165, 175, 185, 195, 205)


def neck_section(depth, mask, column=185):
    """목 옆 같은 세로선에서 위쪽 최저점 이후 다시 돌출된 최대 높이를 잰다."""
    rows = slice(326, 375)
    section = depth[rows, column]
    if not mask[rows, column].all() or not np.isfinite(section).all():
        raise ValueError("목의 측면 단면이 누락됐습니다.")
    return {
        "reboundMm": float(np.max(section - np.minimum.accumulate(section))),
        "depthMm": section.tolist(),
    }


def verify_neck(before, after):
    """턱만 다듬는 단계는 목 단면 전체를 보존한다. 최대 재돌출만 같아도 통과시키지 않는다."""
    for column in NECK_COLUMNS:
        original = neck_section(*before, column)["depthMm"]
        current = neck_section(*after, column)["depthMm"]
        if not np.allclose(original, current, rtol=0, atol=1e-5):
            raise ValueError(f"턱 보정 후 목 {column}열 단면이 변했습니다.")


def lower_chart(archive, aligned, before, after, out):
    """전체 두상 깊이에서 선을 먼저 계산한다. 전후 메시는 같은 기준 척도를 쓴다."""
    chart = Image.new("RGB", (1680, 790), warp.side.DARK)
    pen = ImageDraw.Draw(chart)
    font = ImageFont.truetype(warp.side.FONT, 18, index=1)
    meshes = [warp.rim.read_skin(path) for path in (before, after)]
    with np.load(archive) as data:
        for j, (slot, left, top, width, height, step) in enumerate(WINDOWS):
            ref = data[f"{ear.DEPTH_KEY}{slot}"]
            mask = data[f"{ear.cut.MASK_KEY}{slot}"]
            samples = [ear.render(*mesh, aligned, slot) for mesh in meshes]
            if slot == ear.review.SIDE:
                sections = [neck_section(*pair) for pair in samples]
                for row, pair in zip(sections, samples, strict=True):
                    row["profiles"] = [
                        {"column": col, **neck_section(*pair, column=col)}
                        for col in NECK_COLUMNS
                    ]
            limits = [
                np.percentile(ref[mask], [2, 98]),
                np.percentile(samples[0][0][samples[0][1]], [2, 98]),
            ]
            for i, (depth, valid) in enumerate([(ref, mask), *samples]):
                lo, hi = limits[min(i, 1)]
                field = np.where(valid, (depth - lo) / (hi - lo), 0)
                lines = warp.side.traces(field, valid, step)
                body = np.where(valid, 50 + np.clip(field, 0, 1) * 145, 20).astype(
                    "uint8"
                )
                crop = (left, top, left + width, top + height)
                size = (552, 451 if j == 0 else 285)
                img = Image.fromarray(body).convert("RGB").crop(crop).resize(size)
                alpha = (
                    Image.fromarray(lines)
                    .crop(tuple(v * 4 for v in crop))
                    .resize(size)
                    .point(lambda a: min(255, a * 1.6))
                )
                img.paste(warp.side.CYAN if i else warp.side.GOLD, (0, 0, *size), alpha)
                chart.paste(img, (i * 560, 44 if j == 0 else 501))
                if not j:
                    pen.text(
                        (i * 560 + 12, 10),
                        ["원화 · 추정 깊이", before.name, after.name][i],
                        font=font,
                    )
    chart.save(out / LOWER_CHART)
    (out / LOWER_REPORT).write_text(json.dumps(sections, indent=2, allow_nan=False))


def run(root, source, before, after, out):
    views, archive, _ = ear.inputs(root, source)
    aligned = ear.cut.aligned_views(views)
    slot = ear.review.SIDE
    with np.load(archive) as data:
        ref = data[f"{ear.DEPTH_KEY}{slot}"]
        mask = data[f"{ear.cut.MASK_KEY}{slot}"]
    fields = [ref]
    common = mask.copy()
    results = []
    for path in (before, after):
        depth, visible = ear.render(*warp.rim.read_skin(path), aligned, slot)
        field, valid, _, stats = warp.align(ref, mask, depth, visible, facial=True)
        common &= valid
        fields.append(field)
        results.append(
            {
                "model": path.name,
                "bend": bend(depth),
                "relief": smooth.metrics(depth, visible),
                "rawLinesPx": stats["rawLinesPx"],
            }
        )
    normalized = warp.side.normalize(fields, common)
    sections = mandible_sections(normalized, common)
    distances = warp.side.distances(normalized, common)
    for i, row in enumerate(results):
        row["mandibleContrast"] = sections[i]
        row["contours"] = {name: values[i] for name, values in distances.items()}
    chart = Image.new("RGB", (SIZE * 3, SIZE + 52), warp.side.DARK)
    pen = ImageDraw.Draw(chart)
    font = ImageFont.truetype(warp.side.FONT, 17, index=1)
    for i, (field, title) in enumerate(
        zip(normalized, ["원화 추정 깊이", before.name, after.name], strict=True)
    ):
        lines = warp.side.traces(field, common, 0.04)
        body = np.where(common, np.clip(field * 100 + 40, 0, 180), 18).astype("uint8")
        panel = Image.fromarray(body).convert("RGB")
        alpha = (
            Image.fromarray(lines)
            .resize(panel.size, Image.Resampling.BOX)
            .point(lambda a: min(255, a * 3))
        )
        panel.paste(
            warp.side.GOLD if not i else warp.side.CYAN, (0, 0, SIZE, SIZE), alpha
        )
        pen.text((SIZE * i + 14, 10), title, font=font)
        chart.paste(panel, (SIZE * i, 44))
    out.mkdir(exist_ok=False)
    lower_chart(archive, aligned, before, after, out)
    chart.save(out / CHART)
    payload = json.dumps(results, indent=2, allow_nan=False)
    (out / REPORT).write_text(payload)
    print([row["bend"] for row in results])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "before", "after", "out"):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
