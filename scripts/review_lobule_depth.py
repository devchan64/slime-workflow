"""r27.104 기준 고정 표본에서 등록본들의 귓불 깊이를 같은 조건으로 비교한다."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import numpy as np
from scripts.benchmark_fresh_ear import render, evaluate
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    geometry,
    surface,
    work_review,
    lobule_join,
    lobule_width,
)

ARCHIVE = Path("comparison-r27.106/lobule-regions.npz")
DIGEST = "e2deab88b277d86510b99943bbad8ff3bbc850ecdd695e4dbb39a3d52958cb26"


def fixed_regions(root):
    raw = (root / ARCHIVE).read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("r27.104 귓불 비교 표본을 확인하세요.")
    with np.load(io.BytesIO(raw)) as data:
        masks = data["mask"]
        targets = np.split(data["target"], masks.sum(axis=(1, 2)).cumsum()[:-1])
    return [(i, mask, targets[i]) for i, mask in enumerate(masks)]


def compare(root, keys):
    regions = fixed_regions(root)
    entries = work_review.entries(root)
    rows = []
    for key in (lobule_join.SOURCE, lobule_width.SOURCE, *keys):
        item = entries[key]
        views = fixed_views(root, item)
        raw = work_review.read_asset(root, item, work_review.MODEL)
        points, faces = surface.read_part(
            geometry.parse_binary_model(raw, readonly=True), 0
        )[2:4]
        frames = [render(points, faces, i, view) for i, view in enumerate(views)]
        errors = evaluate(frames, regions)
        rows.append(
            dict(
                reviewId=key,
                sha256=hashlib.sha256(raw).hexdigest(),
                errors=errors,
                mean=float(np.mean(errors)),
            )
        )
    return dict(pixels=[int(mask.sum()) for _, mask, _ in regions], rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("keys", nargs="+")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = compare(args.root.resolve(), args.keys)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2)
