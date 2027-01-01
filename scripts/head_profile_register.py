"""같은 GLB로 8방향·표정·사선 검수를 실행한 뒤 읽기 전용 검수 목록에 추가한다."""

import argparse
import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path

from scripts import ear_primary_stage as stage
from scripts import head_blink_views as blink
from scripts import head_expression_preview as expression
from scripts import head_mapped_ear as ear
from scripts import head_oblique_review as edges
from workflow.domains.modeling_studio import work_review as work

KEY_PREFIX = "head-profile-"
POSE_DIR = "poses"
VIEW_DIR = "views"
EDGE_DIR = "oblique"
MIN_IOU = 0.96
IMAGES = {
    work.COMPARISON: (VIEW_DIR, blink.SHEET),
    work.EYE_OPENING: (VIEW_DIR, blink.EYES),
    work.EXPRESSIONS: (POSE_DIR, expression.CHART),
    work.EVIDENCE: (EDGE_DIR, edges.CHART),
}


def validate(report, poses):
    rows = report["views"]
    if [r["slot"] for r in rows] != list(range(blink.SLOTS)):
        raise ValueError("8방향을 모두 검사하세요.")
    scores = [row["iou"] for row in rows]
    mean = sum(scores) / len(scores)
    if (
        any(not 0 <= score <= 1 for score in scores)
        or mean < MIN_IOU
        or not math.isclose(mean, report["meanIoU"])
    ):
        raise ValueError("실루엣 검사 실패")
    if any(row["closedPx"] != [0, 0] for row in rows):
        raise ValueError("눈 감기 검사 실패")
    expected = [i / 2 for i in range(2 * len(expression.motion.POSES) + 1)]
    if [row["frame"] for row in poses] != expected or any(
        row["self"] or row["contacts"] for row in poses
    ):
        raise ValueError("표정 검사 실패")
    return mean


def run(root, source, before, candidate, revision):
    out = root / (stage.REVISION_PREFIX + revision)
    key = KEY_PREFIX + revision
    if (
        not work.ALLOWED.fullmatch(f"{out.name}/{stage.MODEL}")
        or out.exists()
        or key in work.entries(root)
    ):
        raise ValueError("미사용 검수 리비전을 지정하세요.")
    views, _, _ = ear.inputs(root, source)
    data = (candidate / stage.MODEL).read_bytes()
    with tempfile.TemporaryDirectory(dir=root) as folder:
        temp = Path(folder)
        expression.review(data, views, temp / POSE_DIR)
        blink.run(root, source, temp / POSE_DIR, temp / VIEW_DIR)
        edges.run(root, source, before, temp / POSE_DIR, temp / EDGE_DIR)
        mean = validate(
            json.loads((temp / VIEW_DIR / blink.REPORT).read_text()),
            json.loads((temp / POSE_DIR / expression.REPORT).read_text()),
        )
        record = {
            "label": f"두상·턱선 · 8방향과 표정 · {revision}",
            "meanIoU": mean,
            "slots": list(range(blink.SLOTS)),
        }
        for kind, (sub, name) in {
            work.MODEL: (POSE_DIR, stage.MODEL),
            **IMAGES,
        }.items():
            path = temp / sub / name
            record[kind] = {
                "path": str((out / path.name).relative_to(root)),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        out.mkdir(exist_ok=False)
        for sub in (POSE_DIR, VIEW_DIR, EDGE_DIR):
            for path in (temp / sub).iterdir():
                shutil.move(path, out / path.name)
    work.register(root, {key: record})
    checked = work.load(root, key)
    if checked["sourceHash"] != hashlib.sha256(data).hexdigest():
        raise ValueError("모델 해시가 다릅니다.")
    print(key, mean)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "source", "before", "candidate"):
        parser.add_argument(name, type=Path)
    parser.add_argument("revision")
    run(**vars(parser.parse_args()))
