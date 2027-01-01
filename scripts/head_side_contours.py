"""정합된 전체 두상의 깊이 척도로 측면 등고선을 직접 비교한다."""

import argparse
import json
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts import head_mapped_ear as ear
from scripts import head_rim_sweep as rim

FONT = "/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"
DETAIL = np.s_[147:275, 105:233]
FULL = np.s_[:, :]
GOLD = (255, 202, 76)
CYAN = (78, 230, 248)
DARK = (15, 25, 38)
SIDE = 480
SLOT = ear.review.SIDE


def normalize(fields, mask):
    """원화와 등록본에서 각각 척도를 산출하고 모든 메시에는 등록본 척도를 사용한다."""
    if not mask.any() or any(not np.isfinite(v[mask]).all() for v in fields):
        raise ValueError("공통 깊이 영역을 확인하세요.")
    bounds = [np.percentile(v[mask], [2, 98]) for v in fields[:2]]
    if any(high <= low for low, high in bounds):
        raise ValueError("깊이 범위가 부족합니다.")
    result = []
    for field, (low, high) in zip(fields, [*bounds, bounds[1]], strict=True):
        result.append(np.where(mask, (field - low) / (high - low), 0))
    return result


def traces(field, mask, step):
    """단면 확대 전에 전체 화면에서 등고선을 계산해 잘린 사각 테두리를 배제한다."""
    scale = 4
    enlarged = cv2.resize(field, None, fx=scale, fy=scale)
    valid = cv2.resize(mask.astype("f"), None, fx=scale, fy=scale) > 0.999
    valid = cv2.erode(valid.astype("uint8"), np.ones((3, 3), "uint8")).astype(bool)
    lines = np.zeros(valid.shape, "uint8")
    for level in np.arange(step, 1.25, step):
        region = (enlarged >= level).astype("uint8")
        lines[(region != cv2.erode(region, None)) & valid] = 255
    return lines


def draw(fields, mask, rgb, detail):
    crop = DETAIL if detail else FULL
    step = 0.04 if detail else 0.08
    view = Image.new("RGB", (SIDE * 3 + 48, SIDE + 104), DARK)
    pen = ImageDraw.Draw(view)
    font = ImageFont.truetype(FONT, 18, index=1)
    panels = []
    for field in fields:
        lines = traces(field, mask, step)
        if detail:
            lines = lines[147 * 4 : 275 * 4, 105 * 4 : 233 * 4]
        panels.append(
            cv2.resize(lines, (SIDE, SIDE), interpolation=cv2.INTER_AREA).astype(float)
            / 255
        )
    base = cv2.resize(rgb[crop], (SIDE, SIDE)).astype(float)
    for i, caption in enumerate(
        [
            "원화 r27.1 · 추정 깊이",
            "등록본 r27.174 · 원화와 중첩",
            "신규 후보 · 원화와 중첩",
        ]
    ):
        image = base * (0.85 if not i else 0.38)
        for j, color in [(0, GOLD)] + ([(i, CYAN)] if i else []):
            alpha = np.minimum(1, panels[j] * (1.5 if detail else 4))[:, :, None]
            image = image * (1 - alpha) + alpha * color
        left = 12 + i * (SIDE + 12)
        pen.text((left, 10), caption, font=font)
        view.paste(Image.fromarray(image.astype("uint8")), (left, 45))
    for x, label, color in [
        (12, "금색  원화", GOLD),
        (160, "하늘색  메시", CYAN),
        (
            338,
            f"두상 전체 P2–P98 기준  ·  {step * 100:g}% 간격  ·  메시 높이는 등록본 기준으로 고정",
            "white",
        ),
    ]:
        pen.text((x, SIDE + 58), label, font=font, fill=color)
    return view


REPORT = "distances.json"
REGIONS = {
    "upperRim": (125, 170, 184, 202),
    "innerEar": (135, 202, 190, 241),
    "lobule": (143, 241, 191, 268),
    "cheek": (201, 191, 306, 271),
    "jaw": (196, 275, 340, 345),
}
LIMIT = 12.0


def distances(fields, mask):
    """같은 높이의 선을 전체 화면에서 찾아 양방향으로 측정한다. 먼 선과 누락은 상한으로 기록한다."""
    from scipy.spatial import cKDTree

    samples = {name: [[], []] for name in REGIONS}
    valid = cv2.erode(mask.astype("uint8"), np.ones((3, 3), "uint8")).astype(bool)
    for level in np.arange(0.04, 1.25, 0.04):
        lines = []
        for field in fields:
            region = (field >= level).astype("uint8")
            lines.append(np.argwhere((region != cv2.erode(region, None)) & valid))
        for i, line in enumerate(lines[1:]):
            for start, end in ((lines[0], line), (line, lines[0])):
                if not len(start):
                    continue
                d = cKDTree(end).query(start, distance_upper_bound=LIMIT)[0]
                y, x = start.T
                for name, (x0, y0, x1, y1) in REGIONS.items():
                    samples[name][i].extend(
                        d[(x >= x0) & (x < x1) & (y >= y0) & (y < y1)]
                    )
    return {
        name: [
            {
                "count": len(v),
                "capped": int(np.isinf(v).sum()),
                "meanPx": float(np.minimum(v, LIMIT).mean()) if v else None,
            }
            for v in pair
        ]
        for name, pair in samples.items()
    }


def run(root, source, candidate, out):
    views, archive, _ = ear.inputs(root, source)
    aligned = ear.cut.aligned_views(views)
    trial = ear.review.trial
    before, m = ear.render(*rim.read_skin(source), aligned, SLOT)
    after, n = ear.render(*rim.read_skin(candidate), aligned, SLOT)
    with (
        np.load(root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE) as raw,
        np.load(archive) as data,
    ):
        _, _, xkey, ykey = ear.mapping.MAPPING_FIELDS
        rgb = cv2.remap(
            raw[trial.RGB][SLOT, :, :, :3],
            data[f"{xkey}{SLOT}"].astype("f"),
            data[f"{ykey}{SLOT}"].astype("f"),
            cv2.INTER_LINEAR,
        )
        mask = m & n & data[f"{ear.cut.MASK_KEY}{SLOT}"]
        fields = normalize([data[f"{ear.DEPTH_KEY}{SLOT}"], before, after], mask)
    out.mkdir(exist_ok=False)
    rgb[~mask] = DARK
    (out / REPORT).write_text(
        json.dumps(distances(fields, mask), indent=2, allow_nan=False)
    )
    for detail, filename in ((True, "detail.png"), (False, "full.png")):
        draw(fields, mask, rgb, detail).save(out / filename)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "candidate", "out"):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
