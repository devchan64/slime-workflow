"""두 검수본 사이의 동일 위상 보간 후보에서 턱선 일괄 평가와 전체 평가를 대조한다."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

import numpy as np
from scripts.review_jaw_depth import DEPTH_HASH
from scripts.review_modeling_iris import fixed_views
from workflow.domains.modeling_studio import (
    geometry,
    head_sheet,
    replay_jaw,
    surface,
    trial_review as trial,
    work_review as review,
)


def measure(root, keys, count):
    """모든 방향의 원화선과 추적선이 픽셀 단위로 같을 때만 소요 시간을 반환한다."""
    if not 2 <= count <= 16:
        raise ValueError("후보 수는 2~16개입니다.")
    inputs = root / trial.INPUTS
    archive = inputs / trial.DEPTH / head_sheet.ARCHIVE
    if hashlib.sha256(archive.read_bytes()).hexdigest() != DEPTH_HASH:
        raise ValueError("r27.1 원화 깊이 파일을 확인하세요.")
    entries = review.entries(root)
    meshes = []
    for key in keys:
        item = entries[key]
        fixed_views(root, item)
        blob = review.read_asset(root, item, review.MODEL)
        meshes.append(
            surface.read_part(geometry.parse_binary_model(blob, readonly=True), 0)[2:4]
        )
    (base, faces), (target, other) = meshes
    if base.shape != target.shape or not np.array_equal(faces, other):
        raise ValueError("같은 위상의 검수본이 필요합니다.")
    factors = np.linspace(0, 1, count)
    candidates = [base + (target - base) * factor for factor in factors]
    candidates[-1] = target
    start = perf_counter()
    batch = replay_jaw.measure_batch(candidates, faces, inputs)
    split = perf_counter()
    full = [replay_jaw.measure(points, faces, inputs) for points in candidates]
    end = perf_counter()
    if batch != full:
        raise ValueError("일괄 평가와 전체 평가가 일치하지 않습니다.")
    return dict(
        keys=keys,
        factors=factors.tolist(),
        batchSeconds=split - start,
        fullSeconds=end - split,
        reduction=1 - (split - start) / (end - split),
        measurements=batch,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("keys", nargs=2)
    parser.add_argument("output", type=Path)
    parser.add_argument("--count", type=int, default=8)
    args = parser.parse_args()
    report = measure(args.root.resolve(), args.keys, args.count)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
