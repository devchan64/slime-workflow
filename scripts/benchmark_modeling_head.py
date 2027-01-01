"""동일한 입력을 임시 폴더에 복제해 조형부터 검수 자료 재열기까지 비교한다."""

import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from time import perf_counter

from workflow.domains.modeling_studio import (
    contacts,
    face_motion_review as motion,
    geometry,
    replay_brow_center as brow,
    replay_review as replay,
    section_review,
    surface,
    trial_review as trial,
    work_review as review,
)

REVISION = "r27.68"
EXPRESSION_FILE = "expressions.png"
REFERENCE = "independent"
REUSED = "reused"


def prepare(project, root):
    inputs = project / trial.INPUTS
    destination = root / trial.INPUTS
    for name, expected in replay._fingerprints(inputs).items():
        target = destination / name
        target.parent.mkdir(parents=True, exist_ok=True)
        data = (inputs / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError("복사 중 원화 입력이 변경됐습니다.")
        target.write_bytes(data)
    item = review.entries(project)[brow.SOURCE]
    source = review.read_asset(project, item, review.MODEL)
    target = root / item[review.MODEL]["path"]
    record = trial.store_file(root, target, source)
    (root / review.INDEX).write_text(json.dumps({brow.SOURCE: {review.MODEL: record}}))


def run(root, reuse):
    start = perf_counter()
    result = replay.run(
        root, dict(project=root.name, stage=replay.BROW_FIT, reviewRevision=REVISION)
    )
    key = result["reviewId"]
    item = review.entries(root)[key]
    blob = review.read_asset(root, item, review.MODEL)
    model = geometry.parse_binary_model(blob, readonly=True)
    built = perf_counter()
    parts = contacts.geometry(model)
    points, faces = parts[0]
    structure = dict(
        symmetry=section_review.symmetry(
            points, faces, surface.REFLECTION, surface.PAIR_TOLERANCE
        ),
        closed=[contacts.closed(f) for _, f in parts],
    )
    ready = perf_counter()
    if reuse:
        response = motion.run(
            root, dict(reviewId=key, segment=motion.ALL_SEGMENTS, fullHead=True)
        )
        if response["sourceHash"] != result["sha256"] or not response["passed"]:
            raise ValueError("검수 대상 또는 표정 결과를 확인하세요.")
        rows = response["samples"]
    else:
        rows = []
        for name, step, params in motion.samples():
            report = motion.inspect(*motion.pose(model, params), full_head=True)
            if not motion.passed(report):
                raise ValueError(f"표정 검사 실패 {name} {step}")
            rows.append(
                dict(
                    segment=name,
                    step=step,
                    parameters=params.tolist(),
                    passed=True,
                    **report,
                )
            )
            if step == 3:
                print(name, round(perf_counter() - start, 2), flush=True)
    checked = perf_counter()
    views = json.loads((root / trial.INPUTS / trial.VIEWS).read_text())
    sheet = motion.sheet(blob, views)
    item[review.EXPRESSIONS] = trial.store_file(
        root, root / (trial.GROUP + REVISION) / EXPRESSION_FILE, sheet
    )
    review.register(root, {key: item})
    loaded = review.load(root, key)
    end = perf_counter()
    evidence = dict(
        result=result,
        structure=structure,
        samples=rows,
        files=item,
        triangles=loaded["structure"]["triangles"],
    )
    timing = dict(
        build=built - start,
        geometry=ready - built,
        motion=checked - ready,
        finish=end - checked,
        total=end - start,
    )
    return evidence, timing


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    reference = None
    times = {}
    for mode in (REFERENCE, REUSED):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            prepare(args.project.resolve(), root)
            evidence, timing = run(root, mode == REUSED)
            times[mode] = timing
            (args.output / f"{mode}.json").write_text(
                json.dumps(dict(evidence=evidence, timing=timing), allow_nan=False)
            )
            print(mode, timing, flush=True)
            if reference is not None and reference != evidence:
                raise ValueError("검수 결과가 달라 시간 단축률을 계산할 수 없습니다.")
            reference = evidence
    print(1 - times[REUSED]["total"] / times[REFERENCE]["total"])


if __name__ == "__main__":
    main()
