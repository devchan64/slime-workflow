"""r27.108 또는 r27.114의 단계별 등록과 일괄 제작을 입력 세 파일만 있는 별도 임시 공간에서 측정한다."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from scripts import benchmark_finished_head as bench
from workflow.domains.modeling_studio import (
    ear_consensus,
    ear_landmarks,
    fresh_consensus,
    fresh_detail,
    fresh_landmarks,
    replay_review,
    trial_review,
    work_review,
)

PAIR = "pair"
SERIAL = "serial"
COMBINED = "combined"
REVISIONS = (
    "r27.96",
    "r27.97",
    "r27.99",
    "r27.101",
    "r27.102",
    "r27.103",
    "r27.104",
    "r27.105",
    "r27.106",
    "r27.107",
    fresh_landmarks.REVISION,
)
REGISTERED = f"{replay_review.PREFIX}{ear_landmarks.STAGE}-{fresh_landmarks.REVISION}"


def requests(mode, *, consensus=False):
    if consensus:
        if mode == COMBINED:
            return [
                {
                    "stage": fresh_consensus.STAGE,
                    "reviewRevision": fresh_consensus.REVISION,
                }
            ]
        return requests(mode) + [
            {"stage": tool.STAGE, "reviewRevision": revision}
            for tool, revision, _ in fresh_consensus.STEPS
        ]
    if mode == COMBINED:
        return [
            {"stage": fresh_landmarks.STAGE, "reviewRevision": fresh_landmarks.REVISION}
        ]
    if mode != SERIAL:
        raise ValueError("제작 경로를 확인하세요.")
    steps = fresh_detail.STEPS + fresh_landmarks.STEPS
    return bench.requests(False, True) + [
        {"stage": tool.STAGE, "reviewRevision": revision}
        for (tool, _), revision in zip(steps, REVISIONS, strict=True)
    ]


def measure(project, mode, *, consensus=False):
    actions = requests(mode, consensus=consensus)
    recipe = fresh_consensus if consensus else fresh_landmarks
    registered_key = (
        f"{replay_review.PREFIX}{ear_consensus.STAGE}-{recipe.REVISION}"
        if consensus
        else REGISTERED
    )
    source = project / trial_review.INPUTS
    fingerprints = replay_review._fingerprints(source)
    with TemporaryDirectory() as directory:
        root = Path(directory).resolve()
        for name, digest in fingerprints.items():
            data = (source / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("복사 중 입력이 바뀌었습니다.")
            target = root / trial_review.INPUTS / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        times = []
        start = perf_counter()
        for action in actions:
            result = replay_review.run(root, dict(project=root.name, **action))
            times.append(perf_counter() - start)
            print(action["stage"], round(times[-1], 3), flush=True)
        total = times[-1]
        entries = work_review.entries(root)
        if len(entries) != len(actions):
            raise ValueError("검수본 수가 요청과 다릅니다.")
        item = entries[result["reviewId"]]
        registered = work_review.entries(project)[registered_key]
        hashes = {}
        for field in (work_review.MODEL, work_review.COMPARISON):
            blob = work_review.read_asset(root, item, field)
            if blob != work_review.read_asset(project, registered, field):
                raise ValueError(f"등록본과 다른 결과입니다. {field}")
            hashes[field] = hashlib.sha256(blob).hexdigest()
        if result["sha256"] != recipe.RESULT_HASH or result["inputs"] != fingerprints:
            raise ValueError("기준본과 입력을 확인하세요.")
        return {
            "mode": mode,
            "inputs": fingerprints,
            "assets": hashes,
            "iou": result["iou"],
            "steps": actions,
            "cumulativeSeconds": times,
            "elapsed": total,
        }


def compare(project, *, consensus=False):
    """같은 프로세스에서 순서대로 실행한다. 표정 검사는 시간 비교에 포함하지 않는다."""
    serial = measure(project, SERIAL, consensus=consensus)
    combined = measure(project, COMBINED, consensus=consensus)
    return compare_reports(serial, combined)


def compare_reports(serial, combined):
    """별도 프로세스에서 저장한 결과도 입력·출력·방향별 수치가 같을 때만 비교한다."""
    for field in ("inputs", "assets", "iou"):
        if serial[field] != combined[field]:
            raise ValueError(f"경로 간 차이가 있습니다. {field}")
    return {
        "serial": serial,
        "combined": combined,
        "reduction": 1 - combined["elapsed"] / serial["elapsed"],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("mode", choices=(SERIAL, COMBINED, PAIR))
    parser.add_argument("output", type=Path)
    parser.add_argument("--consensus", action="store_true")
    args = parser.parse_args()
    project = args.project.resolve()
    report = (
        compare(project, consensus=args.consensus)
        if args.mode == PAIR
        else measure(project, args.mode, consensus=args.consensus)
    )
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
