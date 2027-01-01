"""고정 측면 카메라에서 원화 간 턱끝 높이 차이와 메시의 공통 편차를 분리한다."""

import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from workflow.domains.modeling_studio import (
    appearance,
    depth_contours,
    geometry,
    head_sheet,
    replay_jaw,
    surface,
    trial_review,
    work_review,
)

SIDES = (2, 6)
# r27.1의 목 경계와 입술을 피한 턱 아래 구간. 단위는 mm다.
DEPTHS = np.arange(40, 75, dtype=float)
BASE_HEIGHT = 730
MIN_HEIGHT = 710
MAX_HEIGHT = 760


def paired_error(reference, model):
    """같은 깊이에서 두 목표 높이 사이의 모든 값은 평균 절대 오차가 동일하다."""
    reference, model = np.asarray(reference), np.asarray(model)
    if (
        reference.shape != model.shape
        or reference.ndim != 2
        or reference.shape[0] != 2
        or not reference.size
    ):
        raise ValueError("양쪽 측면의 동일한 깊이 표본이 필요합니다.")
    if not np.isfinite(reference).all() or not np.isfinite(model).all():
        raise ValueError("측면 표본에 누락된 높이가 있습니다.")
    shared = model.mean(axis=0)
    lower, upper = reference.min(axis=0), reference.max(axis=0)
    correction = np.clip(shared, lower, upper) - shared
    return dict(
        referenceGapMm=float(np.mean(upper - lower)),
        symmetricMinimumMAEMm=float(np.mean(upper - lower) / 2),
        symmetricModelMAEMm=float(np.mean(abs(reference - shared))),
        outsideIntervalMAEMm=float(np.mean(abs(correction))),
        observedMAEMm=float(np.mean(abs(reference - model))),
        meanProjectionGapMm=float(np.mean(abs(model[0] - model[1]))),
        referenceMm=reference.tolist(),
        modelMm=model.tolist(),
        correctionMm=correction.tolist(),
    )


def underside(mask, slot, view):
    """모델 중심면을 고정 카메라로 투영하고 두 인접 열의 하단 경계를 보간한다."""
    anchors = np.column_stack(
        [np.zeros_like(DEPTHS), np.full_like(DEPTHS, BASE_HEIGHT), DEPTHS]
    )
    points = np.vstack([anchors, anchors[0] + [0, 1, 0]])
    pixels = depth_contours.project(points / 1000, slot, view)
    pixels[:, 1] -= (appearance.FRAME_IMAGE_SHAPE[0] - head_sheet.SIZE) // 2
    scale = pixels[-1, 1] - pixels[0, 1]
    if abs(scale) < 1e-6 or np.ptp(pixels[:-1, 1]) > 0.1:
        raise ValueError("수평 측면 카메라가 필요합니다.")
    columns = pixels[:-1, 0]
    if columns.min() < 0 or columns.max() > mask.shape[1] - 1:
        raise ValueError("턱 아래가 화면을 벗어났습니다.")
    bottom = len(mask) - 1 - mask[::-1].argmax(axis=0)
    heights = BASE_HEIGHT + (bottom + 0.5 - pixels[0, 1]) / scale
    used = np.unique(np.r_[np.floor(columns), np.ceil(columns)].astype(int))
    if not mask[:, used].any(axis=0).all() or np.any(
        (heights[used] < MIN_HEIGHT) | (heights[used] > MAX_HEIGHT)
    ):
        raise ValueError("목 또는 배경과 겹쳐 턱 아래 경계를 분리할 수 없습니다.")
    return np.interp(columns, np.arange(len(bottom)), heights)


def evaluate(root, review):
    inputs = root / trial_review.INPUTS
    views = json.loads((inputs / trial_review.VIEWS).read_text())
    blob = work_review.read_asset(
        root, work_review.entries(root)[review], work_review.MODEL
    )
    _, _, points, faces, _ = surface.read_part(
        geometry.parse_binary_model(blob, readonly=True), 0
    )
    with np.load(inputs / trial_review.DEPTH / head_sheet.ARCHIVE) as data:
        masks = data[trial_review.MASK].astype(bool)
    refs, models = [], []
    for slot in SIDES:
        view = views[slot]
        _, body, _, _ = depth_contours.rasterize(points, faces, slot, view)
        start = (len(body) - head_sheet.SIZE) // 2
        refs.append(underside(masks[slot], slot, view))
        models.append(underside(body[start : start + head_sheet.SIZE], slot, view))
    return dict(
        reviewId=review,
        sha256=hashlib.sha256(blob).hexdigest(),
        depthMm=DEPTHS.tolist(),
        slots=SIDES,
        chin=paired_error(refs, models),
        jaw=replay_jaw.measure(points, faces, inputs),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("review")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = evaluate(args.project.resolve(), args.review)
    with args.output.open("x") as stream:
        json.dump(result, stream, indent=2)
    print({k: v for k, v in result["chin"].items() if isinstance(v, float)})
