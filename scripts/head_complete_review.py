"""등록된 두상의 렌더·동작·최종 판정을 같은 입력으로 재실행한다."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from multiprocessing import get_context
from pathlib import Path
from time import perf_counter

from scripts import head_ear_light as light
from scripts import head_ear_surface_review as surface
from scripts import head_ear_tradeoff as tradeoff
from scripts import head_material_review as material
from scripts import head_motion_audit as audit
from scripts.head_review_benchmark import digest

MOTION = "motion"
MATERIAL = "material"
EAR = "ear"
ASSESSMENT = "assessment.json"
SERIAL = "serial"
PARALLEL = "parallel"
REPORT = "benchmark.json"


def read(folder, name):
    return json.loads((folder / name).read_text())


def run(root, camera, before, review_id, judgement, out, parallel):
    item = audit.work_review.entries(root)[review_id]
    candidate = (root / item[audit.work_review.MODEL]["path"]).parent
    out.mkdir()
    motion = out / MOTION
    ear = out / EAR
    ear.mkdir()
    start = perf_counter()

    def inspect_motion():
        audit.run(root, camera, review_id, motion, concurrent=parallel)

    tasks = [
        inspect_motion,
        lambda: material.run(root, camera, candidate, out / MATERIAL),
        lambda: surface.run(root, camera, before, candidate, ear),
        lambda: tradeoff.run(root, camera, [before, candidate], ear),
        lambda: light.run(root, camera, candidate, ear),
    ]
    if parallel:
        with ThreadPoolExecutor(max_workers=len(tasks)) as pool:
            futures = [pool.submit(task) for task in tasks]
            for future in futures:
                future.result()
    else:
        for task in tasks:
            task()
    result = audit.assessment.run(
        root,
        review_id,
        read(out / MATERIAL, material.KEY),
        read(motion, f"{audit.motion.ALL_SEGMENTS}.json"),
        json.loads(judgement.read_text()),
        studio=read(motion, f"{audit.motion.STUDIO_CYCLE}.json"),
        gaze=read(motion, f"{audit.motion.GAZE_BLINK}.json"),
    )
    (out / ASSESSMENT).write_text(
        json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)
    )
    return perf_counter() - start


def required_outputs():
    """양쪽에서 같은 검사가 누락된 경우도 비교 실패로 처리한다."""
    groups = {
        MOTION: [
            audit.SUMMARY,
            audit.CHART,
            *(f"{segment}.json" for segment in audit.SEGMENTS),
        ],
        MATERIAL: [material.KEY, material.SHEET, material.DETAIL, material.REPORT],
        EAR: [surface.SHEET, surface.REPORT, light.SHEET, tradeoff.REPORT],
    }
    return {ASSESSMENT} | {
        str(Path(group) / name) for group, names in groups.items() for name in names
    }


def compare(serial, parallel, serial_seconds, parallel_seconds):
    """시간이 줄어도 출력 하나라도 달라지면 벤치마크를 실패시킨다."""
    before, after = digest(serial), digest(parallel)
    missing = required_outputs() - before.keys()
    if missing:
        raise ValueError(f"필수 검수 파일 누락 {sorted(missing)}")
    if before != after:
        differences = sorted(
            k for k in before.keys() | after.keys() if before.get(k) != after.get(k)
        )
        raise ValueError(f"전체 검수 산출물 불일치 또는 판정 누락 {differences}")
    return {
        "serialSeconds": serial_seconds,
        "parallelSeconds": parallel_seconds,
        "reduction": 1 - parallel_seconds / serial_seconds,
        "hashes": before,
    }


def isolated_time(args, folder, parallel):
    """각 방식에서 별도로 렌더러를 초기화해 최초 컴파일 비용을 모두 포함한다."""
    with ProcessPoolExecutor(
        max_workers=1, mp_context=get_context(audit.motion.START_METHOD)
    ) as pool:
        return pool.submit(run, *args, folder, parallel).result()


def benchmark(root, camera, before, review_id, judgement, out):
    out.mkdir()
    args = (root, camera, before, review_id, judgement)
    baseline = isolated_time(args, out / SERIAL, False)
    optimized = isolated_time(args, out / PARALLEL, True)
    report = compare(out / SERIAL, out / PARALLEL, baseline, optimized)
    report.update(reviewId=review_id, camera=camera.name, before=before.name)
    (out / REPORT).write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("root", "camera", "before", "review_id", "judgement", "out"):
        parser.add_argument(key, type=str if key == "review_id" else Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--parallel", action="store_true")
    mode.add_argument("--benchmark", action="store_true")
    args = parser.parse_args()
    options = vars(args)
    if options.pop("benchmark"):
        options.pop("parallel")
        print(benchmark(**options))
    else:
        print(run(**options))
