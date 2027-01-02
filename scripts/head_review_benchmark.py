"""같은 두상의 등록 전 검수 시간을 한 번에 한 조건씩 측정한다."""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from time import perf_counter

from scripts import head_profile_register as review


def digest(folder):
    return {
        str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def benchmark(root, source, before, candidate, workers):
    data = (candidate / review.stage.MODEL).read_bytes()
    timings = []
    reference = None
    for count in (1, workers):
        with tempfile.TemporaryDirectory(dir=root) as directory:
            temp = Path(directory)
            start = perf_counter()
            score = review.inspect_candidate(root, source, before, data, temp, count)
            timings.append(perf_counter() - start)
            hashes = digest(temp)
            if reference is not None and reference != hashes:
                raise ValueError("병렬 실행의 검수 결과가 다릅니다.")
            reference = hashes
    return {
        "source": source.name,
        "before": before.name,
        "candidate": candidate.name,
        "meanIoU": score,
        "workers": workers,
        "serialSeconds": timings[0],
        "parallelSeconds": timings[1],
        "reduction": 1 - timings[1] / timings[0],
        "hashes": reference,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "source", "before", "candidate", "report"):
        parser.add_argument(key, type=Path)
    args = vars(parser.parse_args())
    report = args.pop("report")
    result = benchmark(**args, workers=review.expression.MAX_WORKERS)
    with report.open("x") as stream:
        json.dump(result, stream, indent=2)
