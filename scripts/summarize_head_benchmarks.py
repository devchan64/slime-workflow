"""별도로 실행한 r27.114 재현 기록을 검증하고 경로별 중앙값을 계산한다."""

import argparse
import hashlib
import itertools
import json
from math import isfinite
from pathlib import Path
from statistics import median

from scripts import benchmark_head_landmarks as bench
from workflow.domains.modeling_studio import (
    ear_consensus,
    fresh_consensus,
    replay_review,
    trial_review,
    work_review,
)

MODES = (bench.SERIAL, bench.COMBINED)
MIN_RUNS = 3
REGISTERED = f"{replay_review.PREFIX}{ear_consensus.STAGE}-{fresh_consensus.REVISION}"


def validate_time(row):
    """완료 시각이 없거나 단계별 누적 시간이 역전된 측정은 제외하지 않고 오류로 보고한다."""
    times = row["cumulativeSeconds"]
    if (
        len(times) != len(row["steps"])
        or not times
        or times[-1] != row["elapsed"]
        or any(
            type(value) not in (int, float) or not isfinite(value) or value <= 0
            for value in times
        )
        or any(a >= b for a, b in itertools.pairwise(times))
    ):
        raise ValueError("단계별 누적 시간을 확인하세요.")


def summarize(project, paths):
    """입력과 등록 결과가 같은 측정만 묶는다. 시간은 원화 복사 후 최종 검수본 등록까지다."""
    files = [p.resolve(strict=True) for p in paths]
    if len(set(files)) != len(files):
        raise ValueError("같은 측정 파일을 두 번 사용할 수 없습니다.")
    items = work_review.entries(project)
    record = items[REGISTERED]
    inputs = replay_review._fingerprints(project / trial_review.INPUTS)
    assets = {
        name: hashlib.sha256(work_review.read_asset(project, record, name)).hexdigest()
        for name in (work_review.MODEL, work_review.COMPARISON)
    }
    if assets[work_review.MODEL] != fresh_consensus.RESULT_HASH:
        raise ValueError("등록 검수본 해시가 다릅니다.")
    runs = {mode: [] for mode in MODES}
    order = []
    for path in files:
        row = json.loads(path.read_text())
        mode = row["mode"]
        if mode not in MODES or row["steps"] != bench.requests(mode, consensus=True):
            raise ValueError("r27.114 단계 구성이 다릅니다.")
        if row["inputs"] != inputs or row["assets"] != assets:
            raise ValueError("원화 입력이나 등록 산출물이 다릅니다.")
        if len(row["iou"]) != trial_review.VIEW_COUNT or any(
            not 0 <= x <= 1 for x in row["iou"]
        ):
            raise ValueError("8방향 측정이 유효하지 않습니다.")
        validate_time(row)
        if order:
            bench.compare_reports(runs[order[0]][0], row)
        runs[mode].append(row)
        order.append(mode)
    if (
        len(runs[bench.SERIAL]) != len(runs[bench.COMBINED])
        or len(runs[bench.SERIAL]) < MIN_RUNS
    ):
        raise ValueError("두 경로를 같은 횟수로 각각 세 번 이상 측정하세요.")
    durations = {mode: median(row["elapsed"] for row in runs[mode]) for mode in MODES}
    return {
        "reviewId": REGISTERED,
        "order": order,
        "medianSeconds": durations,
        "reduction": 1 - durations[bench.COMBINED] / durations[bench.SERIAL],
        "runs": runs,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("measurements", nargs="+", type=Path)
    args = parser.parse_args()
    report = summarize(args.project.resolve(), args.measurements)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
