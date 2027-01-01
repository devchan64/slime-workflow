"""동일한 눈꺼풀 강도 순서로 변위 재사용 전후를 비교한다. 프로젝트에 파일을 쓰지 않는다."""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

from workflow.domains.modeling_studio import replay_lid_fit as lids, work_review

STRENGTHS = (0.25, 0.5, 0.75, 1.0)
STANDARD = "replay-lidBalance-r27.88"


def independent(root):
    for strength in STRENGTHS:
        lids.clear_offsets()
        yield lids.balanced_from_reviews(root, strength)


def measure(root, reuse):
    lids.clear_offsets()
    results = []
    start = perf_counter()
    candidates = (
        lids.batch_from_reviews(root, STRENGTHS) if reuse else independent(root)
    )
    for blob, report in candidates:
        results.append(dict(sha256=hashlib.sha256(blob).hexdigest(), report=report))
    return perf_counter() - start, results


def compare(root):
    item = work_review.entries(root)[STANDARD]
    expected = hashlib.sha256(
        work_review.read_asset(root, item, work_review.MODEL)
    ).hexdigest()
    try:
        original, before = measure(root, False)
        reused, after = measure(root, True)
        if before != after or after[-1]["sha256"] != expected:
            raise ValueError("조형 결과나 검증 기록이 다릅니다.")
        return dict(
            independentSeconds=original,
            reusedSeconds=reused,
            reduction=1 - reused / original,
            results=after,
        )
    finally:
        lids.clear_offsets()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    print(
        json.dumps(
            compare(parser.parse_args().project.resolve()), indent=2, allow_nan=False
        )
    )
