"""고정 r27.102~111로 턱선 상한을 추정하고 r27.112에 별도 적용한다."""

import argparse
import json
from pathlib import Path
from statistics import median

from workflow.domains.modeling_studio import jaw_limits as limits

TRAIN = range(102, 112)
CHECK = 112
DIRECTORY = "comparison-r27.{}"
TRANSITION = "transition.json"
CRITERIA = "criteria.json"
GROUPS = ((0,), (1, 7), (2, 6))
MEAN_STEP = 0.05


def calibrate(root):
    """같은 턱선은 한 번만 세고 표면도 반복된 측정값을 한 번만 센다."""
    traces = {}
    surface = set()
    results = {}
    source = None
    for number in (*TRAIN, CHECK):
        folder = root / DIRECTORY.format(number)
        data = json.loads((folder / CRITERIA).read_text())
        if source is None:
            source = data["inputs"]
        if data["inputs"] != source or not data["reviewId"].endswith(f"-r27.{number}"):
            raise ValueError("리비전과 평가 입력을 확인하세요.")
        rows = json.loads((folder / TRANSITION).read_text())["after"]["jaw"]
        residual = data["after"]["patches"][limits.UNDER_CHIN]["p95Mm"]
        results[data["reviewId"]] = limits.assess(rows, residual)
        if number in TRAIN:
            indexed = {row["slot"]: row for row in rows}
            key = tuple(tuple(indexed[i]["actual"]) for i in limits.LIMITS)
            traces[key] = indexed
            if residual is not None:
                surface.add(residual)
    estimated = {}
    for group in GROUPS:
        means = [max(row[i]["meanAbsPx"] for i in group) for row in traces.values()]
        peaks = [max(row[i]["maxAbsPx"] for i in group) for row in traces.values()]
        pair = (
            round(round(median(means) / MEAN_STEP) * MEAN_STEP, 2),
            int(median(peaks)),
        )
        estimated.update(dict.fromkeys(group, pair))
    surface_limit = round(median(surface), 3)
    return {
        "inputs": source,
        "uniqueTraces": len(traces),
        "uniqueSurface": len(surface),
        "estimated": estimated,
        "surfaceLimitMm": surface_limit,
        "matchesApplied": estimated == limits.LIMITS
        and surface_limit == limits.SURFACE_LIMIT_MM,
        "holdout": CHECK,
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = calibrate(args.root)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
