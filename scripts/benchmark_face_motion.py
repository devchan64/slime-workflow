"""동일한 등록 GLB의 전체 표정 검사 두 실행을 비교하고 원본 응답을 보존한다."""

import argparse
import json
from pathlib import Path
from time import perf_counter

from workflow.domains.modeling_studio import face_motion_review as motion


def measure(root, review_id, workers):
    start = perf_counter()
    result = motion.run(
        root,
        {
            "reviewId": review_id,
            "segment": motion.ALL_SEGMENTS,
            "fullHead": True,
            "workers": workers,
        },
    )
    return {"elapsed": perf_counter() - start, "result": result}


def compare(serial, parallel, workers):
    """실패 표본이 있더라도 보존하며, 두 응답이 일치할 때만 단축률을 계산한다."""
    result = serial["result"]
    if result != parallel["result"]:
        raise ValueError("순차·병렬 검사 응답이 다릅니다.")
    expected = [(label, index) for label, index, _ in motion.samples()]
    actual = [(row["segment"], row["step"]) for row in result["samples"]]
    parts = len(
        motion.SPLIT_PART_NAMES
        if any("earSeam" in row for row in result["samples"])
        else motion.PART_NAMES
    )
    if actual != expected or any(
        row["pairCount"] != parts * (parts - 1) // 2
        or len(row["selfHitsByPart"]) != parts
        for row in result["samples"]
    ):
        raise ValueError("전체 표정 구간과 부품 검사를 확인하세요.")
    return {
        "workers": workers,
        "serialSeconds": serial["elapsed"],
        "parallelSeconds": parallel["elapsed"],
        "reduction": 1 - parallel["elapsed"] / serial["elapsed"],
        "result": result,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("review_id")
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--workers",
        type=int,
        choices=range(2, motion.MAX_WORKERS + 1),
        default=motion.MAX_WORKERS,
    )
    args = parser.parse_args()
    root = args.root.resolve()
    first = measure(root, args.review_id, 1)
    second = measure(root, args.review_id, args.workers)
    report = compare(first, second, args.workers)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
