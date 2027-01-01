"""등록된 두상과 동일한 비교표·표정 검사·육안 판정을 모아 검수 결과를 출력한다."""

import numpy as np
import argparse
import hashlib
import json
from pathlib import Path

from workflow.domains.modeling_studio import (
    blink_clearance,
    contacts,
    face_motion_review as motion,
    geometry,
    head_assessment,
    ear_assessment,
    replay_review,
    section_review,
    surface,
    trial_review,
    work_review,
)

SYMMETRY_ERRORS = (
    "unmatchedVertices",
    "missingReflectedFaces",
    "reversedFaces",
    "uncheckedFaces",
    "crossingFaces",
)
HASH = "sha256"
SOURCE = "sourceHash"
PART_COUNT = len(motion.PART_NAMES)


FORM_PARTS = ("jaw", "earOuter", "earInner")
FORM_GRADES = "formGrades"


def verified_grades(grades, form):
    """턱·귀의 단색 또는 등고선 판정이 없으면 긍정 등급을 보류한다. 기존 C는 보존한다."""
    if not isinstance(form, dict) or form.keys() - set(FORM_PARTS):
        raise ValueError("단색·등고선 검수 부위를 확인하세요.")
    if any(
        value not in head_assessment.GRADES
        for value in (*grades.values(), *form.values())
    ):
        raise ValueError("육안 등급을 확인하세요.")
    result = grades.copy()
    for part in FORM_PARTS:
        if head_assessment.REWORK in (grades.get(part), form.get(part)):
            result[part] = head_assessment.REWORK
        elif part not in form or part not in grades:
            result.pop(part, None)
        else:
            result[part] = max(
                grades[part], form[part], key=head_assessment.GRADES.index
            )
    return result


def select_column(key, digest, inputs):
    if key["inputs"] != replay_review._fingerprints(inputs) or key[
        "views"
    ] != json.loads((inputs / trial_review.VIEWS).read_text()):
        raise ValueError("비교표의 원화·깊이맵·카메라가 현재 입력과 다릅니다.")
    matches = [item for item in key["columns"] if item[HASH] == digest]
    if len(matches) != 1:
        raise ValueError("동일한 GLB가 비교표에 정확히 한 번 필요합니다.")
    return matches[0]


def validate_row(row):
    if (
        row.get("passed", True) is not True
        or row["pairCount"] != PART_COUNT * (PART_COUNT - 1) // 2
        or row.get("selfHitsByPart") != [0] * PART_COUNT
        or row.get("contacts") != []
        or type(row.get("selfHits")) is not int
        or not motion.passed(row)
    ):
        raise ValueError("전체 두상 검사 결과를 확인하세요.")


def motion_coverage(report, studio, gaze):
    """자세·해시 검증 후 실제 검사한 표본과 부품 쌍 수를 합산한다."""
    rows = [
        row
        for group in (report, studio, gaze)
        if group is not None
        for row in group["samples"]
    ]
    return dict(
        extended=studio is not None and gaze is not None,
        partChecks=sum(len(row["selfHitsByPart"]) for row in rows),
        pairChecks=sum(row["pairCount"] for row in rows),
        selfHits=sum(row["selfHits"] for row in rows),
        contacts=sum(len(row["contacts"]) for row in rows),
        maxRootErrorMm=max(row["rootErrorMm"] for row in rows),
    )


def validate_samples(report, digest, *, segment=motion.ALL_SEGMENTS):
    """부분 검사와 이전 모델의 검사 기록을 배제한다. 과거 보고서에는 구간 필드가 없다."""
    if (
        report[SOURCE] != digest
        or report.get(motion.SEGMENT, motion.ALL_SEGMENTS) != segment
        or report.get("passed", True) is not True
    ):
        raise ValueError("표정 검사 모델 또는 구간을 확인하세요.")
    rows = report["samples"]
    for row, (name, index, params) in zip(rows, motion.samples(), strict=True):
        if segment == motion.STUDIO_CYCLE:
            params = motion.studio_angles(params)
        if (row[motion.SEGMENT], row["step"], row["parameters"]) != (
            name,
            index,
            params.tolist(),
        ):
            raise ValueError("표정 구간 또는 자세가 다릅니다.")
        validate_row(row)
    return min(row["clearanceMm"] for row in rows)


def validate_gaze(report, digest, pivots):
    """좌우 독립 회전부터 근거리 수렴·정면 복귀까지 실제 모델의 축으로 대조한다."""
    if (
        report[SOURCE] != digest
        or report.get(motion.SEGMENT) != motion.GAZE_BLINK
        or report.get("passed") is not True
    ):
        raise ValueError("독립 시선 검사 모델 또는 구간을 확인하세요.")
    rows = report["samples"]
    for row, (name, (left, right, blink)) in zip(
        rows, motion.gaze_cases(pivots), strict=True
    ):
        if (
            row["case"] != name
            or not np.array_equal(row["eyeAngles"], [left, right])
            or not np.array_equal(row["blink"], blink)
            or len(row["eyeErrorMm"]) != 2
            or not all(
                0 <= value <= motion.EYE_TOLERANCE_MM for value in row["eyeErrorMm"]
            )
        ):
            raise ValueError("독립 시선 자세 또는 안구 회전 오차를 확인하세요.")
        validate_row(row)
    return min(row["clearanceMm"] for row in rows)


def run(root, review_id, key, report, judgement, *, studio=None, gaze=None):
    item = work_review.entries(root)[review_id]
    blob = work_review.read_asset(root, item, work_review.MODEL)
    digest = hashlib.sha256(blob).hexdigest()
    column = select_column(key, digest, root / trial_review.INPUTS)
    if judgement[SOURCE] != digest:
        raise ValueError("육안 판정 모델이 다릅니다.")
    minimum = validate_samples(report, digest)
    model = geometry.parse_binary_model(blob, readonly=True)
    counts = {motion.ALL_SEGMENTS: len(report["samples"])}
    if (studio is None) != (gaze is None):
        raise ValueError(
            "확장 검사에는 스튜디오 표정과 독립 시선 기록이 모두 필요합니다."
        )
    if studio is not None:
        _, pivots = motion.pose(model, np.zeros(8))
        minimum = min(
            minimum,
            validate_samples(studio, digest, segment=motion.STUDIO_CYCLE),
            validate_gaze(gaze, digest, pivots),
        )
        counts.update(
            {
                motion.STUDIO_CYCLE: len(studio["samples"]),
                motion.GAZE_BLINK: len(gaze["samples"]),
            }
        )
    parts = contacts.geometry(model)
    if len(parts) != PART_COUNT:
        raise ValueError("통합 두상 부품 수를 확인하세요.")
    symmetry = section_review.symmetry(
        *parts[0], surface.REFLECTION, surface.PAIR_TOLERANCE
    )
    continuous = blink_clearance.inspect(model, motion.pose, motion.PART_NAMES)
    coverage = motion_coverage(report, studio, gaze)
    checks = dict(
        symmetry=not any(symmetry[k] for k in SYMMETRY_ERRORS),
        closedSurface=all(contacts.closed(faces) for _, faces in parts),
        selfIntersectionFree=coverage["selfHits"] == 0,
        eyeClearance=minimum > 0 and continuous["passed"],
    )
    form = judgement.get(FORM_GRADES, {})
    grades = verified_grades(judgement["grades"], form)
    ears = ear_assessment.assess(judgement.get(ear_assessment.FIELD, {}))
    grades = ear_assessment.restrict(grades, ears)
    return dict(
        item=column,
        symmetry=symmetry,
        checks=checks,
        eyeMinMm=minimum,
        blinkClearance=continuous,
        samples=sum(counts.values()),
        samplesBySegment=counts,
        motionCoverage=coverage,
        grades=grades,
        formGrades=form,
        earAssessment=ears,
        submittedGrades=judgement["grades"],
        assessment=head_assessment.assess(column["iou"], checks, grades),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("review_id")
    parser.add_argument("key", type=Path)
    parser.add_argument("motion", type=Path)
    parser.add_argument("judgement", type=Path)
    parser.add_argument("--studio", type=Path)
    parser.add_argument("--gaze", type=Path)
    args = parser.parse_args()
    data = run(
        args.project.resolve(),
        args.review_id,
        *(
            json.loads(path.read_text())
            for path in (args.key, args.motion, args.judgement)
        ),
        studio=json.loads(args.studio.read_text()) if args.studio else None,
        gaze=json.loads(args.gaze.read_text()) if args.gaze else None,
    )
    print(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False))
