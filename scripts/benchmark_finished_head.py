"""원화와 깊이·카메라만 격리해 제작에서 전체 표정 검사까지의 시간을 대조한다."""

import argparse
import json
import hashlib
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from workflow.domains.modeling_studio import (
    face_motion_review as motion,
    fresh_ear,
    fresh_face,
    fresh_finished,
    fresh_balanced,
    cheek_volume,
    jaw_balance,
    head_sheet,
    rear_ear,
    replay_ear_relief,
    replay_review as replay,
    trial_review as trial,
    work_review,
)

FACE_REVISION = "r27.90"
EAR_REVISION = "r27.92"
FINAL_REVISION = "r27.93"
CHEEK_REVISION = "r27.94"
BALANCED_REVISION = "r27.95"
BALANCED_REVIEW = f"{replay.PREFIX}{jaw_balance.STAGE}-{BALANCED_REVISION}"


def requests(combined, balanced=False):
    if balanced:
        if combined:
            return [dict(stage=fresh_balanced.STAGE, reviewRevision=BALANCED_REVISION)]
        return requests(False) + [
            dict(stage=cheek_volume.STAGE, reviewRevision=CHEEK_REVISION),
            dict(stage=jaw_balance.STAGE, reviewRevision=BALANCED_REVISION),
        ]
    if combined:
        return [dict(stage=fresh_finished.STAGE, reviewRevision=FINAL_REVISION)]
    ear = dict(stage=fresh_ear.STAGE, reviewRevision=EAR_REVISION)
    ear.update(zip(replay_ear_relief.FIELDS, fresh_finished.EAR_STRENGTHS, strict=True))
    return [
        dict(stage=fresh_face.STAGE, reviewRevision=FACE_REVISION),
        ear,
        dict(stage=rear_ear.STAGE, reviewRevision=FINAL_REVISION),
    ]


def measure(project, combined, balanced=False):
    """입력 복사를 마친 시점부터 마지막 표정 검사 응답까지 재고 임시 등록본은 정리한다."""
    with TemporaryDirectory() as folder:
        root = Path(folder).resolve()
        for relative in (
            replay.REFERENCE,
            trial.VIEWS,
            Path(trial.DEPTH) / head_sheet.ARCHIVE,
        ):
            source = project / trial.INPUTS / relative
            if source.resolve() != source or not source.is_file():
                raise ValueError("실제 원화 제작 입력 파일만 지정하세요.")
            dest = root / trial.INPUTS / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, dest)
        start = perf_counter()
        times = []
        for request in requests(combined, balanced):
            data = replay.run(root, dict(project=root.name, **request))
            times.append(perf_counter() - start)
        key = data["reviewId"]
        record = work_review.entries(root)[key]
        result = motion.run(
            root,
            dict(
                reviewId=key,
                segment=motion.ALL_SEGMENTS,
                fullHead=True,
                workers=motion.MAX_WORKERS if combined else 1,
            ),
        )
        elapsed = perf_counter() - start
        result.pop("reviewId")
        return dict(
            elapsed=elapsed,
            times=times,
            inputs=data["inputs"],
            sha256=data["sha256"],
            iou=data["iou"],
            comparison=record[work_review.COMPARISON]["sha256"],
            motion=result,
        )


def compare(serial, combined, balanced=False):
    """임시 검수 ID와 측정 시간을 제외한 모든 산출물이 같아야 한다."""
    for key in ("inputs", "sha256", "iou", "comparison", "motion"):
        if serial[key] != combined[key]:
            raise ValueError(f"두 제작 경로의 검수 결과가 다릅니다. {key}")
    checks = serial["motion"]
    if (
        serial["sha256"]
        != (fresh_balanced.RESULT_HASH if balanced else fresh_finished.RESULT_HASH)
        or checks["sourceHash"] != serial["sha256"]
    ):
        raise ValueError("검수 기준과 표정 입력이 일치하지 않습니다.")
    expected = [(label, index) for label, index, _ in motion.samples()]
    if [(row["segment"], row["step"]) for row in checks["samples"]] != expected:
        raise ValueError("표정 순환 검사가 누락됐습니다.")
    if checks.get("passed") is not True:
        raise ValueError("표정 검사에 실패했습니다.")
    return dict(
        serial=serial,
        combined=combined,
        reduction=1 - combined["elapsed"] / serial["elapsed"],
    )


def verify_registered(project, report):
    """측정 종료 뒤 기존 검수본과 대조한다. 생성 폴더에 기준본을 전달하지 않는다."""
    item = work_review.entries(project)[BALANCED_REVIEW]
    expected = {}
    for field, kind in (
        ("sha256", work_review.MODEL),
        ("comparison", work_review.COMPARISON),
    ):
        data = work_review.read_asset(project, item, kind)
        expected[field] = hashlib.sha256(data).hexdigest()
    expected["inputs"] = replay._fingerprints(project / trial.INPUTS)
    for row in (report["serial"], report["combined"]):
        for field, value in expected.items():
            if row[field] != value:
                raise ValueError(f"등록본과 제작 결과가 다릅니다. {field}")
    return dict(reviewId=BALANCED_REVIEW, **expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--balanced", action="store_true", help="광대와 턱선까지 r27.95로 재현"
    )
    args = parser.parse_args()
    project = args.project.resolve()
    report = compare(
        measure(project, False, args.balanced),
        measure(project, True, args.balanced),
        args.balanced,
    )
    if args.balanced:
        report["registered"] = verify_registered(project, report)
    with args.output.open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
