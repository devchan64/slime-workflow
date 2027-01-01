"""고정 시점 턱선의 평균·최대 오차와 턱밑 잔차를 보정 전후로 비교한다."""

import argparse
import json
from math import isfinite
from pathlib import Path

import numpy as np

from workflow.domains.modeling_studio import replay_jaw

UNDER_CHIN = "underChin"
BEFORE = "before"
AFTER = "after"


def measurements(record):
    """열별 추적선을 다시 계산해 반올림한 평균으로 퇴행이 가려지는 것을 막는다."""
    traces = {}
    for row in record["jaw"]:
        slot = row["slot"]
        actual = np.asarray(row["actual"], dtype=float)
        target = np.asarray(row["target"], dtype=float)
        if (
            slot in traces
            or actual.ndim != 1
            or not actual.size
            or actual.shape != target.shape
            or not np.isfinite([actual, target]).all()
        ):
            raise ValueError("방향별 턱선 좌표를 확인하세요.")
        traces[slot] = (row["startX"], target, actual - target)
    residual = record["p95Mm"][UNDER_CHIN]
    if set(traces) != set(replay_jaw.SLOTS) or not isfinite(residual) or residual < 0:
        raise ValueError("5방향과 턱밑 표면 잔차가 필요합니다.")
    return traces, residual


def compare(report):
    """같은 원화 추적선의 변화만 비교한다. 통과해도 육안 등급은 별도로 판정한다."""
    old, prior = measurements(report[BEFORE])
    new, current = measurements(report[AFTER])
    views = []
    for slot in replay_jaw.SLOTS:
        x, target, before = old[slot]
        start, reference, after = new[slot]
        if x != start or not np.array_equal(target, reference):
            raise ValueError("원화 추적선 또는 열의 시작점이 다릅니다.")
        mean = float(abs(after).mean() - abs(before).mean())
        peak = float(abs(after).max() - abs(before).max())
        columns = np.flatnonzero(abs(after) > abs(before).max())
        views.append(
            {
                "slot": slot,
                "meanDeltaPx": mean,
                "peakDeltaPx": peak,
                "exceeded": [
                    {
                        "x": int(x + i),
                        "beforePx": float(before[i]),
                        "afterPx": float(after[i]),
                    }
                    for i in columns
                ],
                "passed": mean <= 0 and peak <= 0,
            }
        )
    return {
        "views": views,
        "underChinDeltaMm": current - prior,
        "passed": current <= prior and all(row["passed"] for row in views),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transition", type=Path)
    args = parser.parse_args()
    result = compare(json.loads(args.transition.read_text()))
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(0 if result["passed"] else 1)
