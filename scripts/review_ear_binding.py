"""분리 귀와 맞닿는 두상 경계의 미세한 턱 가중치만 제거하고 표정 전 구간을 검수한다."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from workflow.domains.modeling_studio import (
    display_glb,
    ear_cut,
    ear_seam,
    geometry,
    ocular_rig,
    replay_mouth,
    surface,
)
from workflow.domains.modeling_studio import face_motion_review as motion
from workflow.domains.modeling_studio import trial_review as trial
from workflow.domains.modeling_studio import work_review as work

SOURCE = "ear-oblique-fit-r27.145"
DIGEST = "fb72d24fcc754f396dc950c5223cdc5b40919905ae5ff83600aa2b46510ece2b"
NAME = "ear-binding"
SHEET = "expressions.png"


def pin(blob):
    if hashlib.sha256(blob).hexdigest() != DIGEST:
        raise ValueError("분리 귀 기준본 해시가 다릅니다.")
    model = geometry.parse_binary_model(blob)
    parts, _ = motion.pose(model, np.zeros(8))
    if len(parts) != len(motion.SPLIT_PART_NAMES) or not ear_seam.aligned(
        ear_seam.inspect(parts)
    ):
        raise ValueError("절개선 대응을 확인하세요.")
    node, prim, _, faces = next(iter(model.collect_mesh_parts()))
    skin = model.document[ocular_rig.SKINS][model.nodes[node][ocular_rig.SKIN]]
    if skin["joints"] != [model.names[ocular_rig.ROOT], model.names[replay_mouth.JAW]]:
        raise ValueError("두상과 턱 본 순서를 확인하세요.")
    edges, counts, _ = surface.edge_table(faces)
    ids = np.unique(edges[counts == 1])
    attrs = prim[display_glb.ATTRIBUTES]
    weights = model.read_accessor_values(attrs[geometry.VERTEX_WEIGHT_FIELD]).copy()
    count = int(np.count_nonzero(weights[ids, 1]))
    weights[ids] = [1, 0, 0, 0]
    attrs[geometry.VERTEX_WEIGHT_FIELD] = model.append_accessor_values(
        weights, geometry.GLB_QUATERNION_FORMAT
    )
    out = display_glb.compact_model(model)
    saved = geometry.parse_binary_model(out, readonly=True)
    neutral, _ = motion.pose(saved, np.zeros(8))
    for (p, f), (q, g) in zip(parts, neutral, strict=True):
        if not np.array_equal(f, g) or np.max(abs(p - q)) > ear_seam.TOLERANCE:
            raise ValueError("중립 형상 또는 면 연결이 변경되었습니다.")
    return out, count


def check(blob):
    model = geometry.parse_binary_model(blob, readonly=True)
    report = motion.blink_clearance.inspect(model, motion.pose, motion.SPLIT_PART_NAMES)
    if not report["passed"]:
        raise ValueError("연속 눈 감기 간격을 확인하세요.")
    _, pivots = motion.pose(model, np.zeros(8))
    checks = {}
    for segment in motion.PARALLEL_SEGMENTS:
        sequence = (
            list(motion.gaze_cases(pivots))
            if segment == motion.GAZE_BLINK
            else list(motion.samples())
        )
        rows = motion.parallel_checks(blob, sequence, segment, motion.MAX_WORKERS)
        if len(rows) != len(sequence) or not all(
            row["passed"] and row["pairCount"] == 66 for row in rows
        ):
            raise ValueError(f"{segment} 동작 중 절개선과 관통을 확인하세요.")
        checks[segment] = rows
    return {"blink": report, "checks": checks}


def run(root, revision):
    if not trial.REVISION.fullmatch(revision):
        raise ValueError("검수 번호를 확인하세요.")
    source = work.entries(root)[SOURCE]
    blob, count = pin(work.read_asset(root, source, work.MODEL))
    register_checked(root, revision, blob, count, check(blob))


def register_checked(root, revision, blob, count, report):
    """같은 검수 실행에서 나온 3개 구간을 확인한 뒤 모델과 비교표를 함께 등록한다."""
    if not trial.REVISION.fullmatch(revision) or not report["blink"]["passed"]:
        raise ValueError("검수 번호 또는 연속 폐안 검사 실패")
    source = work.entries(root)[SOURCE]
    model = geometry.parse_binary_model(blob, readonly=True)
    _, pivots = motion.pose(model, np.zeros(8))
    for segment in motion.PARALLEL_SEGMENTS:
        rows = report["checks"][segment]
        if segment == motion.GAZE_BLINK:
            expected = [key for key, _ in motion.gaze_cases(pivots)]
            actual = [row["case"] for row in rows]
        else:
            expected = [(key, step) for key, step, _ in motion.samples()]
            actual = [(row[motion.SEGMENT], row["step"]) for row in rows]
        if expected != actual or not all(
            row["passed"]
            and motion.passed(row)
            and row["pairCount"] == 66
            and len(row["selfHitsByPart"]) == 12
            and ear_seam.aligned(row["earSeam"])
            for row in rows
        ):
            raise ValueError(f"{segment} 전체 표본을 확인하세요.")
    inputs = root / trial.INPUTS
    scores, png = trial.compare(blob, inputs)
    if np.mean(scores) < max(0.96, source["meanIoU"]):
        raise ValueError("중립 실루엣이 퇴행했습니다.")
    folder = root / (trial.GROUP + revision) / NAME
    report.update(
        source=DIGEST, sha256=hashlib.sha256(blob).hexdigest(), pinned=count, iou=scores
    )
    trial.store_file(
        root, folder / trial.REPORT, json.dumps(report, allow_nan=False).encode()
    )
    sheet = motion.sheet(blob, json.loads((inputs / trial.VIEWS).read_text()))
    entry = {
        "label": f"귀 절개선 고정 · 미접합 · {revision}",
        "meanIoU": float(np.mean(scores)),
        work.MODEL: trial.store_file(root, folder / ear_cut.MODEL_FILE, blob),
        work.COMPARISON: trial.store_file(root, folder / ear_cut.COMPARISON_FILE, png),
        work.EXPRESSIONS: trial.store_file(root, folder / SHEET, sheet),
    }
    work.register(root, {f"{NAME}-{revision}": entry})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("revision")
    args = parser.parse_args()
    run(args.root.resolve(), args.revision)
