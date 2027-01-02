"""시작본과 마지막 조형량을 고정해 중간 계산 재사용의 효과를 측정한다."""

import argparse
import json
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import numpy as np

from workflow.domains.modeling_studio import eye_opening as eye
from workflow.domains.modeling_studio import profile_recipe as recipe


def reference_crop(screen, triangles):
    """기존 삼각형별 최소·최대 좌표 비교를 대조군으로 유지한다."""
    corners = screen[triangles, :2]
    return (corners.max(1) >= 0).all(1) & (
        corners.min(1) < np.array([eye.WIDTH, eye.HEIGHT]) * eye.ZOOM
    ).all(1)


def serial_preview(register, root, source, before, blob, temp, workers, data, views):
    eyes = recipe.inspect_eyes(data, blob, views)
    register.inspect_candidate(root, source, before, blob, temp, workers)
    return eyes


def benchmark(root: Path, offset: float):
    """고정 구간만 예열한다. 두 실행 모두 최종 조형과 검수 전체를 수행한다."""
    request = {
        recipe.STAGE: recipe.FULL,
        recipe.head_sequence.RESUME: recipe.EYE_SOURCES[recipe.FULL],
        recipe.VALUE: offset,
    }
    recipe.options(request)
    original = recipe.build_eyes
    durations = []

    def timed(data, stage, amount):
        start = perf_counter()
        blob = original(data, stage, amount)
        if stage == recipe.FULL:
            durations.append(perf_counter() - start)
        return blob

    recipe.eye_prefix.cache_clear()
    try:
        entry = recipe.work_review.entries(root)[recipe.EYE_SOURCES[recipe.FULL]]
        data = recipe.work_review.read_asset(root, entry, recipe.work_review.MODEL)
        recipe.eye_prefix(bytes(data), recipe.FULL)
        results = []
        totals = []
        with patch.object(recipe, "build_eyes", timed):
            for reuse in (True, False):
                if not reuse:
                    recipe.eye_prefix.cache_clear()
                start = perf_counter()
                crop = eye.crop_triangles if reuse else reference_crop
                preview = recipe.inspect_preview if reuse else serial_preview
                with (
                    patch.object(eye, "crop_triangles", crop),
                    patch.object(recipe, "inspect_preview", preview),
                ):
                    results.append(recipe.run(root, request))
                totals.append(perf_counter() - start)
                if recipe.eye_prefix.cache_info().hits != int(reuse):
                    raise ValueError("고정 구간 재사용 조건이 다릅니다.")
        if results[0] != results[1] or results[0]["registered"]:
            raise ValueError("같은 입력의 검수 결과가 다르거나 등록됐습니다.")
        return {
            "request": request,
            "preview": results[0],
            "withReuseSeconds": {"build": durations[0], "total": totals[0]},
            "withoutReuseSeconds": {"build": durations[1], "total": totals[1]},
            "buildReduction": 1 - durations[0] / durations[1],
            "totalReduction": 1 - totals[0] / totals[1],
        }
    finally:
        recipe.eye_prefix.cache_clear()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--offset", type=float, default=0.01)
    args = parser.parse_args()
    report = benchmark(args.root, args.offset)
    with args.report.open("x") as stream:
        json.dump(report, stream, indent=2)
