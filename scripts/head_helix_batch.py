"""중간 평활 단계를 재사용하고 독립 실행과 같은 GLB를 생성한다."""

import argparse
import hashlib
import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter

from scripts import head_helix_shear as rim

REPORT = "batch.json"
PREFIX = "pass-"


def encode_candidate(data, advance_mm, points):
    model, original, _ = rim.prepare(data, advance_mm)
    return rim.encode(model, original, points, advance_mm)


def candidates(data, advance_mm, counts):
    """최대 세 개의 독립 GLB 인코딩을 평활 계산과 겹쳐 실행한다."""
    _, part, q = rim.prepare(data, advance_mm)
    with ThreadPoolExecutor(max_workers=3) as pool:
        pending = []
        for n, points in rim.rim_candidates(q, part[3], counts):
            pending.append((n, pool.submit(encode_candidate, data, advance_mm, points)))
            if len(pending) == 3:
                index, job = pending.pop(0)
                yield index, job.result()
        for index, job in pending:
            yield index, job.result()


def save(folder, n, blob):
    path = folder / f"{PREFIX}{n}"
    path.mkdir()
    (path / rim.MODEL).write_bytes(blob)
    return hashlib.sha256(blob).hexdigest()


def run(source, out, counts, advance_mm, benchmark):
    data = (source / rim.MODEL).read_bytes()
    out.mkdir(exist_ok=False)
    report = {
        "sourceHash": hashlib.sha256(data).hexdigest(),
        "advanceMm": advance_mm,
        "candidates": {},
    }
    start = perf_counter()
    for n, blob in candidates(data, advance_mm, counts):
        report["candidates"][n] = save(out, n, blob)
    report["batchSeconds"] = perf_counter() - start
    if benchmark:
        with tempfile.TemporaryDirectory(dir=out) as temp:
            start = perf_counter()
            for n in counts:
                model, part, points = rim.prepare(data, advance_mm)
                q = rim.fair_rim(points, part[3], passes=n)
                blob = rim.encode(model, part, q, advance_mm)
                if save(Path(temp), n, blob) != report["candidates"][n]:
                    raise ValueError("개별 생성과 일괄 생성 결과가 다릅니다.")
            report["separateSeconds"] = perf_counter() - start
        report["reduction"] = 1 - report["batchSeconds"] / report["separateSeconds"]
    (out / REPORT).write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("counts", type=int, nargs="+")
    parser.add_argument("--advance-mm", type=float, default=0)
    parser.add_argument("--benchmark", action="store_true")
    run(**vars(parser.parse_args()))
