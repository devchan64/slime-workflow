"""고정 양측면의 입술 외곽을 절개 높이 위아래에서 원화 마스크와 비교한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    depth_contours,
    lip_profile,
    replay_mouth,
    trial_review,
    work_review,
)

SIDES = ((2, 1), (6, -1))
RADIUS_PX = 12


def edge(mask, rows, direction):
    """앞쪽일수록 큰 값으로 변환해 반대편 카메라에서도 양수가 돌출을 뜻한다."""
    if min(rows) < 0 or max(rows) >= len(mask) or not mask[rows].any(axis=1).all():
        raise ValueError("입술 구간에 유효한 외곽이 없습니다.")
    return np.where(
        mask[rows], direction * np.arange(mask.shape[1]), -mask.shape[1]
    ).max(axis=1)


def compare(root, options):
    item = work_review.entries(root)[lip_profile.SOURCE]
    views = fixed_views(root, item)
    source = work_review.read_asset(root, item, work_review.MODEL)
    if hashlib.sha256(source).hexdigest() != lip_profile.DIGEST:
        raise ValueError("입술 기준본을 확인하세요.")
    with np.load(
        root
        / trial_review.INPUTS
        / trial_review.DEPTH
        / trial_review.head_sheet.ARCHIVE
    ) as sheet:
        masks = sheet[trial_review.MASK].astype(bool)
    points, faces, _ = trial_review.assembled(source)
    frames = []
    for slot, direction in SIDES:
        view = views[slot]
        mask = depth_contours.rasterize(points, faces, slot, view)[1]
        crop = (len(mask) - len(masks[slot])) // 2
        center = depth_contours.project(points[[replay_mouth.SEAM_CENTER]], slot, view)[
            0, 1
        ]
        rows = round(center) + np.arange(-RADIUS_PX, RADIUS_PX + 1)
        target = edge(masks[slot], rows - crop, direction)
        frames.append(
            (slot, direction, rows, target, edge(mask, rows, direction) - target)
        )
    results = []
    for raw in options:
        blob, _ = lip_profile.from_reviews(root, profile=lip_profile.Profile.parse(raw))
        adjusted, triangles, _ = trial_review.assembled(blob)
        sides = []
        for slot, direction, rows, target, before in frames:
            mask = depth_contours.rasterize(adjusted, triangles, slot, views[slot])[1]
            after = edge(mask, rows, direction) - target
            sides.append(
                dict(
                    slot=slot,
                    beforePx=before.tolist(),
                    afterPx=after.tolist(),
                    beforeMAE=float(abs(before).mean()),
                    afterMAE=float(abs(after).mean()),
                )
            )
        results.append(
            dict(profile=raw, sha256=hashlib.sha256(blob).hexdigest(), sides=sides)
        )
    return dict(sourceHash=lip_profile.DIGEST, radiusPx=RADIUS_PX, results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("profiles", type=json.loads)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = compare(args.project.resolve(), args.profiles)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
