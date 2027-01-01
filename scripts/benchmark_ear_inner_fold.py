"""동일 조건에서 반복 조형과 GLB 생성 시간을 분리하고 출력 해시를 대조한다."""

import hashlib
import json
from statistics import median
from time import perf_counter

from scripts import fit_ear_inner_fold as fit
from workflow.domains.modeling_studio import (
    geometry,
    lip_profile,
    replay_brow,
    replay_lid_fit,
    surface,
)

PRESETS = tuple(
    fit.Fold(*args)
    for args in (
        (0, 87, 1),
        (2, 87, 1),
        (2, 87, 0.5),
        (2, 87, 1, 0.9),
        (1, 85, 1),
        (1.6, 86, 1),
    )
)


def independent(points, faces, view):
    for spec in PRESETS:
        base = fit.rim(points)
        candidate = fit.sculpt(base, fit.fold_field(base, view), spec)
        lip_profile.deformation_report(points, candidate, faces)
        yield candidate


def measure(blob, camera, repeats=3):
    """측정 순서를 교대로 바꾸며 기하 결과나 최종 GLB가 다르면 중단한다."""
    if (
        hashlib.sha256(blob).hexdigest() != fit.SOURCE_HASH
        or hashlib.sha256(camera).hexdigest() != replay_lid_fit.CAMERA_HASH
    ):
        raise ValueError("기준 두상과 카메라를 확인하세요.")
    if repeats < 1:
        raise ValueError("반복 횟수는 양수여야 합니다.")
    points, faces = surface.read_part(
        geometry.parse_binary_model(blob, readonly=True), 0
    )[2:4]
    view = json.loads(camera)[fit.REAR_SLOT]
    runs = [[], []]
    for iteration in range(repeats):
        for batch in (iteration % 2, 1 - iteration % 2):
            start = perf_counter()
            results = list(
                fit.shape_many(points, faces, view, PRESETS)
                if batch
                else independent(points, faces, view)
            )
            runs[batch].append(perf_counter() - start)
            hashes = [hashlib.sha256(a.tobytes()).hexdigest() for a in results]
            if iteration == 0 and not batch:
                expected = hashes
            if hashes != expected:
                raise ValueError("정점 좌표가 다릅니다.")
    start = perf_counter()
    original = [
        hashlib.sha256(replay_brow.build(blob, lambda _, result=a: result)).hexdigest()
        for a in independent(points, faces, view)
    ]
    middle = perf_counter()
    optimized = [
        hashlib.sha256(data).hexdigest()
        for data in fit.candidates(blob, camera, PRESETS)
    ]
    end = perf_counter()
    if original != optimized:
        raise ValueError("생성 GLB가 다릅니다.")
    return {
        "sculptSeconds": runs,
        "medianSeconds": list(map(median, runs)),
        "exportWithSculptSeconds": [middle - start, end - middle],
        "glbHashes": original,
    }
