"""같은 귀 표면이 각 시점에서 차지하는 픽셀 수와 깊이 오차를 따로 기록한다."""

import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from scripts.benchmark_fresh_ear import render, calibrate, evaluate, DEPTH_HASH
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    auricle_turn as turn,
    depth_contours as dc,
    geometry,
    head_sheet,
    surface,
    trial_review as trial,
    work_review as review,
)

SIDES = (2, 6)


def visible_faces(points, faces, slot, views):
    projected = dc.project(points, slot, views[slot])
    indices, _ = dc.visible_triangle_samples(projected, faces)
    start = (len(indices) - head_sheet.SIZE) // 2
    crop = indices[start : start + head_sheet.SIZE]
    return crop[crop >= 0]


def inner_faces(points, faces, views):
    """기준 두상 측면에 보이는 귀 안쪽 근사 영역을 고정한다. 뒤쪽 피부를 제외한다."""
    x, y, z = points.T * 1000
    inside = (
        (abs(x) > 68) & (abs(x) < 87) & (y > 798) & (y < 833) & (z < -7) & (z > -32)
    )
    seen = np.zeros(len(points), dtype=bool)
    for slot in SIDES:
        seen[faces[visible_faces(points, faces, slot, views)]] = True
    return (inside & seen)[faces].sum(1) >= 2


def common_regions(regions, frames):
    """고정 표본이 외곽 밖으로 나갔을 때 공통 표본과 제외 픽셀 수를 함께 반환한다."""
    common = []
    lost = []
    for slot, mask, target in regions:
        valid = mask.copy()
        for images in frames:
            valid &= np.isfinite(images[slot])
        if valid.sum() < 10:
            raise ValueError("귀 깊이 공통 표본이 부족합니다.")
        common.append((slot, valid, target[valid[mask]]))
        lost.append(int(mask.sum() - valid.sum()))
    return common, lost


def compare(root, key, previous=None):
    items = review.entries(root)

    def read(name):
        item = items[name]
        blob = review.read_asset(root, item, review.MODEL)
        model = geometry.parse_binary_model(blob, readonly=True)
        return (
            surface.read_part(model, 0)[2:4],
            fixed_views(root, item),
            hashlib.sha256(blob).hexdigest(),
        )

    (base, faces), views, digest = read(turn.SOURCE)
    (candidate, other), camera, after = read(key)
    if (
        digest != turn.DIGEST
        or camera != views
        or base.shape != candidate.shape
        or not np.array_equal(faces, other)
    ):
        raise ValueError("같은 카메라와 r27.106 두상 위상이 필요합니다.")
    path = root / trial.INPUTS / trial.DEPTH / head_sheet.ARCHIVE
    if hashlib.sha256(path.read_bytes()).hexdigest() != DEPTH_HASH:
        raise ValueError("r27.1 깊이맵을 확인하세요.")
    with np.load(path) as data:
        masks, depth = data[trial.MASK], data[trial.DEPTH]
    selected = inner_faces(base, faces, views)

    def frames(points):
        return [render(points, faces, i, v) for i, v in enumerate(views)]

    original = frames(base)
    regions = calibrate(original, frames(turn.shape(base, 8, 1)), masks, depth)

    current = frames(candidate)
    extra = {}
    if previous is not None:
        (prior, triangles), prior_views, prior_hash = read(previous)
        if (
            prior_views != views
            or prior.shape != base.shape
            or not np.array_equal(triangles, faces)
        ):
            raise ValueError("이전 후보의 카메라와 위상이 다릅니다.")
        earlier = frames(prior)
        regions, lost = common_regions(regions, [earlier, current])
        extra.update(
            previousHash=prior_hash,
            excludedPixels=lost,
            sharedPixels=[int(m.sum()) for _, m, _ in regions],
        )

    def measure(points, images):
        counts = [
            int(selected[visible_faces(points, faces, i, views)].sum())
            for i in range(len(views))
        ]
        return dict(innerPixels=counts, depthError=evaluate(images, regions))

    if previous is not None:
        extra.update(previous=measure(prior, earlier))
    return dict(
        **extra,
        sourceHash=digest,
        candidateHash=after,
        depthSlots=[i for i, _, _ in regions],
        before=measure(base, original),
        after=measure(candidate, current),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("review")
    parser.add_argument("output", type=Path)
    parser.add_argument("--previous")
    args = parser.parse_args()
    report = compare(args.root.resolve(), args.review, args.previous)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2)
