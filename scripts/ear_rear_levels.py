"""반전 후면의 공통 영역에서 전체 깊이와 국소 굴곡의 등고선을 별도로 비교한다."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import binary_erosion, distance_transform_edt

from scripts import ear_primary_review as review

SHEET = "rear-levels.png"
REPORT = "rear-levels.json"
LEVELS = np.arange(1, 10) / 10
BOX = np.s_[160:288, 40:120]
SIZE = (320, 512)


def levels(field, mask, *, bounds=None):
    """편집 전후 비교에서는 동일한 깊이 범위를 지정해 등고선 높이를 고정할 수 있다."""
    low, high = np.percentile(field[mask], [5, 95]) if bounds is None else bounds
    if not high > low:
        raise ValueError("유효한 깊이 변화가 없습니다.")
    normalized = (field - low) / (high - low)
    traces = []
    for height in LEVELS:
        region = normalized >= height
        traces.append(region & ~binary_erosion(region) & mask)
    return normalized, traces


def distance(target, actual):
    errors = []
    for a, b in zip(target, actual, strict=True):
        if not a.any() or not b.any():
            raise ValueError("대응 등고선이 없습니다.")
        errors.append(
            float(
                (
                    distance_transform_edt(~a)[b].mean()
                    + distance_transform_edt(~b)[a].mean()
                )
                / 2
            )
        )
    return errors


def panel(field, mask):
    values, traces = levels(field, mask)
    gray = np.where(mask, np.clip(values * 130 + 40, 30, 190), 18).astype(np.uint8)
    rgb = np.repeat(gray[:, :, None], 3, 2)
    for i, trace in enumerate(traces):
        rgb[trace] = (255, 209, 61) if i == 4 else (28, 227, 218)
    return Image.fromarray(rgb[BOX]).resize(SIZE, Image.Resampling.NEAREST), traces


def run(root, before, after, out):
    inputs = root / review.trial.INPUTS
    views = json.loads((inputs / review.trial.VIEWS).read_text())
    slot = review.REAR
    with np.load(inputs / review.trial.DEPTH / review.trial.head_sheet.ARCHIVE) as data:
        ref = data[review.trial.DEPTH][slot, :, ::-1].astype(float)
        common = data[review.trial.MASK][slot, :, ::-1].astype(bool) & np.isfinite(ref)
    fields = [ref]
    for source in (before, after):
        with np.load(source / review.SAMPLES) as model:
            actual, valid = review.projected(
                review.world(model[review.BASE], views),
                model[review.FACES],
                views,
                slot,
                ref.shape,
            )
        fields.append(actual[:, ::-1])
        common &= valid[:, ::-1]
    mask = binary_erosion(common, iterations=2)
    sheet = Image.new("RGB", (960, 1100), "#112230")
    pen = ImageDraw.Draw(sheet)
    stats = {}
    for j, kind in enumerate(("Depth", "Detail")):
        traces = []
        for i, (field, name) in enumerate(
            zip(fields, ("Reference", "Before", "After"), strict=True)
        ):
            image, lines = panel(review.relief(field, common) if j else field, mask)
            traces.append(lines)
            sheet.paste(image, (320 * i, 550 * j + 35))
            pen.text((320 * i + 10, 550 * j + 10), f"{kind} / {name}", fill="white")
        stats[kind] = [distance(traces[0], t) for t in traces[1:]]
        print(kind, np.mean(stats[kind], axis=1))
    sheet.save(out / SHEET)
    (out / REPORT).write_text(json.dumps(stats, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "before", "after", "out"):
        parser.add_argument(key, type=Path)
    run(**vars(parser.parse_args()))
