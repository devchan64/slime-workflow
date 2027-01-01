"""검사한 이륜 후보를 동일 프로젝트의 읽기 전용 작업 검수 목록에 추가한다."""

import hashlib
import io
import json

import numpy as np
from PIL import Image

from scripts import fit_ear_inner_fold as fit
from scripts.review_ear_batch import review
from workflow.domains.modeling_studio import face_motion_review as motion
from workflow.domains.modeling_studio import (
    geometry,
    replay_review as replay,
    head_sequence,
    head_sheet,
    surface,
)
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work

FOLDER = "inner-fold"
MODEL_FILE = "model.glb"
COMPARISON_FILE = "comparison.png"
CONTOURS_FILE = "contours.png"
POSE_FILE = "expressions.png"
MIN_MEAN = 0.96
SLOTS = (2, 1, 3, 6, 7, 5)


def validate_checks(digest, expression, gaze, transfer):
    """다른 모델의 보고서와 부분 검사 결과의 혼입을 막는다."""
    if (
        expression["sourceHash"] != digest
        or gaze["sourceHash"] != digest
        or transfer["candidateHash"] != digest
        or transfer["sourceHash"] != fit.SOURCE_HASH
    ):
        raise ValueError("검사 대상의 해시가 다릅니다.")
    expected = [(label, index) for label, index, _ in motion.samples()]
    for report in (expression, transfer):
        if [(row["segment"], row["step"]) for row in report["samples"]] != expected:
            raise ValueError("표정 전환 검사 표본이 누락됐습니다.")
    if [row["case"] for row in gaze["samples"]] != [
        name for name, _ in motion.gaze_cases(np.zeros((2, 3)))
    ]:
        raise ValueError("시선 검사가 누락됐습니다.")
    if not transfer["passed"] or any(
        row["pairCount"] != 45 or not row["passed"] or not motion.passed(row)
        for row in expression["samples"] + gaze["samples"]
    ):
        raise ValueError("전체 부품 교차와 동작 검사를 확인하세요.")


def register(root, revision, source, spec, expression, gaze, transfer):
    """원본을 다시 조형하고 검수 자료가 완성된 뒤에만 목록에 추가한다."""
    if not trial.REVISION.fullmatch(revision):
        raise ValueError("검수 번호를 확인하세요.")
    inputs = root / trial.INPUTS
    fingerprints = replay._fingerprints(inputs)
    camera = (inputs / trial.VIEWS).read_bytes()
    archive = inputs / trial.DEPTH / head_sheet.ARCHIVE
    if hashlib.sha256(archive.read_bytes()).hexdigest() != head_sequence.DEPTH_HASH:
        raise ValueError("원화 깊이 자료가 다릅니다.")
    blob = next(fit.candidates(source, camera, [spec]))
    validate_checks(hashlib.sha256(blob).hexdigest(), expression, gaze, transfer)
    scores, png = trial.compare(blob, inputs)
    mean = float(np.mean(scores))
    if not np.isfinite(mean) or mean < MIN_MEAN:
        raise ValueError("실루엣 하한을 확인하세요.")
    points, faces, views = fit.inputs(source, camera)
    candidate, indices = surface.read_part(
        geometry.parse_binary_model(blob, readonly=True), 0
    )[2:4]
    if not np.array_equal(indices, faces):
        raise ValueError("후보의 면 순서가 다릅니다.")
    with np.load(archive, allow_pickle=False) as data:
        reports, panels = review(
            [fit.rim(points), candidate],
            faces,
            views,
            data[trial.MASK],
            data[trial.DEPTH],
        )
    image = Image.fromarray(np.vstack([np.asarray(panels[0][i]) for i in SLOTS]))
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    folder = root / (trial.GROUP + revision) / FOLDER
    key = f"{FOLDER}-{revision}"
    files = {
        work.MODEL: (MODEL_FILE, blob),
        work.COMPARISON: (COMPARISON_FILE, png),
        work.EAR_VOLUME: (CONTOURS_FILE, buf.getvalue()),
        work.EXPRESSIONS: (POSE_FILE, motion.sheet(blob, views)),
    }
    record = {"label": f"귓바퀴 접힘 · {revision} · 검수 중", "meanIoU": mean}
    for kind, (name, payload) in files.items():
        record[kind] = trial.store_file(root, folder / name, payload)
    evidence = {
        "parameters": fit.asdict(spec),
        "iou": scores,
        "expression": expression,
        "gaze": gaze,
        "transfer": transfer,
        "contourSlots": SLOTS,
        "comparison": reports[0],
    }
    trial.store_file(
        root,
        folder / trial.REPORT,
        json.dumps(evidence, allow_nan=False, sort_keys=True).encode(),
    )
    if fingerprints != replay._fingerprints(inputs):
        raise ValueError("조형 중 원화나 카메라 입력이 변경됐습니다.")
    binding = dict(
        review=record,
        inputs=fingerprints,
        reportHash=hashlib.sha256((folder / trial.REPORT).read_bytes()).hexdigest(),
    )
    trial.store_file(
        root,
        folder / replay.REVIEW_BINDING,
        json.dumps(binding, allow_nan=False, sort_keys=True).encode(),
    )
    work.register(root, {key: record})
    return key
