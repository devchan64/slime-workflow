"""r27.90과 귀 조형 후보를 변위가 보이는 동일 픽셀에서 비교한다."""

import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.ndimage import binary_erosion
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    depth_contours as dc,
    fresh_ear,
    fresh_face,
    geometry,
    head_sheet,
    shape_evidence,
    surface,
    trial_review as t,
    work_review as w,
)

SLOTS = (6, 2, 7, 1, 5, 3, 0, 4)
MIDLINE = (0, 4)
TABLE = "compare.png"
REPORT = "depth.json"


def run(root, key, output):
    entries = w.entries(root)
    base, trial = entries[fresh_ear.SOURCE], entries[key]
    views = fixed_views(root, base)
    if (
        views != fixed_views(root, trial)
        or base[w.MODEL]["sha256"] != fresh_face.RESULT_HASH
    ):
        raise ValueError("두 검수본의 기준 입력을 확인하세요.")

    def skin(item):
        raw = w.read_asset(root, item, w.MODEL)
        return surface.read_part(geometry.parse_binary_model(raw, readonly=True), 0)[
            2:4
        ]

    p, f = skin(base)
    q, faces = skin(trial)
    if not np.array_equal(f, faces) or not np.array_equal(p[:, 1:], q[:, 1:]):
        raise ValueError("같은 두상에서 귀의 좌우 깊이만 변경한 후보가 필요합니다.")
    with np.load(root / t.INPUTS / t.DEPTH / head_sheet.ARCHIVE) as archive:
        data = {field: archive[field] for field in (t.RGB, t.MASK, t.DEPTH)}
    metrics = []
    rows = []
    for i in SLOTS:
        frames = []
        for pts in (p, q):
            d, m, _, shades, *_ = shape_evidence.project(pts, f, i, views[i])
            sl = slice((len(d) - head_sheet.SIZE) // 2, (len(d) + head_sheet.SIZE) // 2)
            image = shades.mean(axis=2).astype("uint8")
            image[~m] = 255
            frames.append((d[sl], m[sl], np.repeat(image[sl, :, None], 3, 2)))
        (a, m, before), (b, n, after) = frames
        diff = abs(a - b) > 0.025
        use = diff & binary_erosion(m & n & data[t.MASK][i].astype(bool), iterations=2)
        if use.sum() < 10:
            continue
        y, x = np.where(use)
        ai = data[t.DEPTH][i]
        scale, offset = dc.fit_relative_depth(
            ai,
            a,
            binary_erosion(m & n & data[t.MASK][i].astype(bool) & ~diff, iterations=5),
        )
        ref = ai * scale + offset
        record = dict(slot=i, count=int(use.sum()))
        for name, arr in [("base", a), ("trial", b)]:
            residual = (arr - ref)[use]
            record[name] = dict(
                mae=float(abs(residual).mean()),
                centered=float(abs(residual - np.median(residual)).mean()),
            )
        metrics.append(record)

        if i in MIDLINE:
            continue
        cy, cx = round(y.mean()), round(x.mean())
        rows.append(
            np.hstack(
                [
                    im[cy - 49 : cy + 49, cx - 49 : cx + 49]
                    for im in (data[t.RGB][i], before, after)
                ]
            )
        )

    if not rows:
        raise ValueError("측면이나 사선에 유효한 깊이 변화가 없습니다.")
    output.mkdir(parents=True, exist_ok=False)
    report = dict(
        sourceHash=base[w.MODEL]["sha256"],
        candidateHash=trial[w.MODEL]["sha256"],
        views=metrics,
    )
    (output / REPORT).write_text(json.dumps(report, indent=2, allow_nan=False))
    image = Image.fromarray(np.vstack(rows))
    image.resize((image.width * 2, image.height * 2)).save(output / TABLE)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("key")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.root.resolve(), args.key, args.output)
