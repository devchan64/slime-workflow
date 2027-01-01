"""원화 재생성 명령. 미리보기는 저장하지 않고 명시한 번호에만 검수본을 등록한다."""

import hashlib
import json
from pathlib import Path

import numpy as np

from . import (
    contract,
    ear_graft,
    replay_aperture,
    replay_lid_arc,
    replay_eyeliner,
    head_replay,
    replay_lashes,
    head_sheet,
    production,
    trial_review as trial,
    work_review,
)

PROJECT = "project"
STAGE = "stage"
REVIEW_REVISION = "reviewRevision"
SPLIT = "split"
LIDS = "lids"
MOUTH = "mouth"
GAZE = "gaze"
LASHES = "lashes"
GRAFT = "earGraft"
APERTURE = "aperture"
LID_ARC = "lidArc"
EYELINER = "eyeliner"
LASH_STYLE = "lashStyle"
RECIPES = {
    EYELINER: (replay_eyeliner.from_reviews, "아이라인 곡선과 색상"),
    LID_ARC: (replay_lid_arc.from_reviews, "눈꺼풀 곡선과 속눈썹 음영"),
    APERTURE: (replay_aperture.from_reviews, "눈 간격과 눈꺼풀 개폐 폭"),
    GRAFT: (ear_graft.from_reviews, "귀 · 눈꺼풀 · 구강 통합"),
    SPLIT: (head_replay.rebuild, "독립 안구"),
    LIDS: (head_replay.rebuild_with_lids, "시선과 눈 감기"),
    MOUTH: (head_replay.rebuild_with_mouth, "구강과 표정"),
    GAZE: (head_replay.rebuild_with_gaze, "안구 중심과 반경"),
    LASHES: (head_replay.rebuild_with_lashes, "위 눈꺼풀과 속눈썹"),
}
REFERENCE = contract.STUDIO_FILE_NAMES[production.REFERENCE_KIND]
PREFIX = "replay-"
ARTIFACT_FOLDER = "replay"


def _fingerprints(inputs: Path):
    files = (
        inputs / REFERENCE,
        inputs / trial.DEPTH / head_sheet.ARCHIVE,
        inputs / trial.VIEWS,
    )
    result = {}
    for path in files:
        if path.resolve() != path.absolute() or not path.is_file():
            raise ValueError(
                "프로젝트의 원화, 깊이 캐시와 고정 카메라 파일을 확인하세요."
            )
        result[str(path.relative_to(inputs))] = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
    return result


def run(root: Path, request: dict):
    if request.keys() - {PROJECT, STAGE, REVIEW_REVISION, LASH_STYLE}:
        raise ValueError("프로젝트, 재생성 단계, 속눈썹 설정과 검수 번호만 지정하세요.")
    stage = request.get(STAGE)
    if not isinstance(stage, str) or stage not in RECIPES:
        raise ValueError(
            "독립 안구, 눈 감기, 구강, 안구 중심 또는 속눈썹 재생성, 귀 이식, 눈 간격 또는 눈꺼풀 곡선·아이라인 단계를 지정하세요."
        )
    revision = request.get(REVIEW_REVISION)
    if REVIEW_REVISION in request and (
        not isinstance(revision, str) or not trial.REVISION.fullmatch(revision)
    ):
        raise ValueError("검수 번호는 rYY.N 형식입니다.")
    options = {}
    if LASH_STYLE in request:
        values = request[LASH_STYLE]
        if stage != LASHES or not isinstance(values, dict):
            raise ValueError("속눈썹 단계에만 속눈썹 설정 객체를 지정하세요.")
        try:
            options = dict(style=replay_lashes.LashStyle(**values))
        except TypeError as exc:
            raise ValueError("지원하지 않는 속눈썹 설정입니다.") from exc
    inputs = root / trial.INPUTS
    fingerprints = _fingerprints(inputs)
    generate, label = RECIPES[stage]
    if stage in (GRAFT, APERTURE, LID_ARC, EYELINER):
        blob, report = generate(root)
    else:
        blob, report = generate(
            inputs / REFERENCE, inputs / trial.DEPTH / head_sheet.ARCHIVE, **options
        )
    scores, png = trial.compare(blob, inputs)
    if _fingerprints(inputs) != fingerprints:
        raise ValueError(
            "재생성 중 입력이 바뀌었습니다. 원화를 확인한 뒤 다시 실행하세요."
        )
    mean = float(np.mean(scores))
    if (
        len(scores) != trial.VIEW_COUNT
        or not np.isfinite(scores).all()
        or mean < contract.SILHOUETTE_TARGET_IOU
    ):
        raise ValueError("8방향 평균 실루엣이 검수 기준에 미달했습니다.")
    result = dict(
        stage=stage,
        inputs=fingerprints,
        sha256=hashlib.sha256(blob).hexdigest(),
        iou=scores,
        meanIoU=mean,
        registered=False,
    )
    if revision:
        key = f"{PREFIX}{stage}-{revision}"
        folder = root / (trial.GROUP + revision) / ARTIFACT_FOLDER
        record = dict(
            label=f"{label} · {revision}"
            if stage in (GRAFT, APERTURE, LID_ARC, EYELINER)
            else f"원화 재생성 · {label} · {revision}",
            meanIoU=mean,
            model=trial.store_file(
                root, folder / contract.STUDIO_FILE_NAMES[work_review.MODEL], blob
            ),
            comparison=trial.store_file(
                root, folder / contract.STUDIO_FILE_NAMES[work_review.COMPARISON], png
            ),
        )
        result.update(reviewId=key, registered=True)
        # 실행마다 달라지는 소요 시간은 응답에만 포함해 동일 입력 재시도를 허용한다.
        evidence = dict(
            stage=stage,
            inputs=fingerprints,
            iou=scores,
            review=record,
            hashes=[row["sha256"] for row in report["stages"]],
        )
        if LASH_STYLE in request:
            evidence[LASH_STYLE] = dict(sorted(request[LASH_STYLE].items()))
        trial.store_file(
            root,
            folder / trial.REPORT,
            json.dumps(
                evidence, ensure_ascii=False, allow_nan=False, indent=2
            ).encode(),
        )
        # 나중에 추가된 검수 이미지도 등록 시 다시 검증한다.
        existing = work_review.entries(root).get(key, {})
        for field in work_review.OPTIONAL_IMAGES:
            if field in existing:
                record[field] = existing[field]
        work_review.register(root, {key: record})
    return dict(result, trace=report)
