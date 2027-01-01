"""눈꺼풀 검수표와 일괄 조형에 같은 시점별 퇴행 기준을 적용한다."""

import json
import numpy as np
from . import (
    eye_opening,
    face_motion_review,
    geometry,
    head_sheet,
    replay_bridge_fit,
    trial_review,
    work_review,
)
from .eye_opening import CROPS

CORNER_IOU = "cornerIoU"
INPUTS = "inputs"
REVIEW = "review"
DEPTH_ERROR = "depthMm"
SLOPE_ERROR = "slopeMmPerPx"
EXPOSURE_IOU = "iou"
BEFORE = "before"
AFTER = "after"


def regressions(rows, corners, regions):
    """증감 방향이 다른 겹침과 깊이 오차를 개별 비교한다. 평균으로 누락을 상쇄하지 않는다."""
    if len(rows) != len(CROPS) or len(corners) != len(CROPS):
        raise ValueError("정면과 두 사선의 양쪽 눈 표본이 필요합니다.")
    issues = []
    for i, (row, (old, new)) in enumerate(zip(rows, corners, strict=True)):
        for metric, a, b in (
            (CORNER_IOU, old, new),
            (EXPOSURE_IOU, row[BEFORE][EXPOSURE_IOU], row[AFTER][EXPOSURE_IOU]),
        ):
            if not (0 <= a <= 1 and 0 <= b <= 1):
                raise ValueError("눈 겹침률은 0~1 사이여야 합니다.")
            if b < a:
                issues.append(dict(crop=i, metric=metric, before=a, after=b))
    for region, samples in regions.items():
        for index, sample in enumerate(samples):
            for metric in (DEPTH_ERROR, SLOPE_ERROR):
                a, b = sample[BEFORE][metric], sample[AFTER][metric]
                if not (0 <= a < np.inf and 0 <= b < np.inf):
                    raise ValueError(
                        "깊이와 경사 오차에 유한한 음이 아닌 수가 필요합니다."
                    )
                if b > a:
                    issues.append(
                        dict(
                            region=region,
                            sample=index,
                            metric=metric,
                            before=a,
                            after=b,
                        )
                    )
    return issues


def measure_skin(baseline, candidate, views, inputs):
    before, faces = baseline
    after, other = candidate
    if before.shape != after.shape or not np.array_equal(faces, other):
        raise ValueError("같은 얼굴 메시 위상이 필요합니다.")
    with np.load(inputs / trial_review.DEPTH / head_sheet.ARCHIVE) as data:
        regions = replay_bridge_fit.measure_regions(
            before, before, after, faces, views, data
        )
        sides = replay_bridge_fit.measure_brow_sides(before, after, faces, views, data)
    return dict(central=regions[True], outer=regions[False], skin=sides)


def skin(blob):
    model = geometry.parse_binary_model(blob, readonly=True)
    parts, _ = face_motion_review.pose(model, np.zeros(8))
    return parts[0]


def baseline(root, key, fingerprints, views):
    """검수 등록 시점의 입력과 모델이 모두 같은 경우에만 기준 표본을 만든다."""
    if not isinstance(key, str) or key not in (entries := work_review.entries(root)):
        raise ValueError("등록된 비교 기준 검수본이 필요합니다.")
    item = entries[key]
    blob = work_review.read_asset(root, item, work_review.MODEL)
    model = item[work_review.MODEL]
    path = (root / model["path"]).with_name(trial_review.REPORT)
    if path.resolve() != path.absolute() or not path.is_file():
        raise ValueError("비교 기준의 재생성 기록을 확인하세요.")
    record = json.loads(path.read_text())
    if (
        record.get(INPUTS) != fingerprints
        or record.get(REVIEW, {}).get(work_review.MODEL) != model
    ):
        raise ValueError("비교 기준의 원화·깊이맵·카메라 또는 모델이 다릅니다.")
    return skin(blob), eye_opening.compare_openings(blob, views), model["sha256"]


def compare(reference, blob, openings, views, inputs):
    base_skin, base_eyes, digest = reference
    rows = []
    corners = []
    if len(base_eyes) != len(CROPS) or len(openings) != len(CROPS):
        raise ValueError("양쪽 눈의 세 방향 표본을 확인하세요.")
    for index, (old, new) in enumerate(zip(base_eyes, openings, strict=True)):
        if (old["slot"], old["centerX"]) != CROPS[index] or (
            new["slot"],
            new["centerX"],
        ) != CROPS[index]:
            raise ValueError("정면과 앞 사선의 눈 위치를 확인하세요.")
        rows.append(dict(before=old, after=new))
        corners.append((old[CORNER_IOU], new[CORNER_IOU]))
    measurements = measure_skin(base_skin, skin(blob), views, inputs)
    issues = regressions(rows, corners, measurements)
    return dict(baselineHash=digest, regressions=issues, measurements=measurements)
