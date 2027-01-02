"""같은 GLB로 8방향·표정·사선 검수를 실행한 뒤 읽기 전용 검수 목록에 추가한다."""

import argparse
import hashlib
import json
import math
import shutil
import tempfile
from pathlib import Path

import numpy as np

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


LOCKED_PROJECT = "표준-마네킨-두상-정면적층"
EAR_BASELINES = {
    "comparison-r27.240": "60c3abf9d5cd03676617079362baf54972acdbd6db6c42e51fd2af833e335dee",
    "comparison-r27.252": "cfe28431834a314d024c2103a92d3f8db3c3a474f42c93bc088045a0cc2453cc",
    "comparison-r27.265": "2d9db07c0e6bf8fecc821cd04e324cdf0753a82dcc7ab92c35f7c342ecd25dc5",
}


def verify_restored_ears(original, edited, restored, candidate):
    """복원 정점과 귀 뿌리의 인접 면을 고정한다. 대응이 사라지면 재검수가 필요하다."""
    p, f = restored
    q, g = candidate
    if any(points.shape != p.shape for points in (original, edited, q)):
        raise ValueError("귀 정점 대응이 변경됐습니다.")
    changed = np.any(original != edited, axis=1)
    if not changed.any() or not np.array_equal(p[changed], original[changed]):
        raise ValueError("귀 복원 기준이 다릅니다.")
    x, y, z = p.T * 1000
    protected = changed | ((abs(x) > 66) & (y > 780) & (y < 850) & (z > -50) & (z < 0))
    moved = protected & np.any(q != p, axis=1)
    if moved.any():
        raise ValueError(f"r27.240 복원 귀 정점 {moved.sum()}개가 변경됐습니다.")
    if not np.array_equal(f[protected[f].any(1)], g[protected[g].any(1)]):
        raise ValueError("복원 귀의 연결 면이 변경됐습니다.")
    return int(protected.sum())


def check_project_ears(root, data):
    """이 프로젝트의 신규 검수 등록에만 적용하며 과거 시험본은 변경하지 않는다."""
    from workflow.domains.modeling_studio import surface

    if root.resolve().name != LOCKED_PROJECT:
        return

    def head(blob):
        model = blink.geometry.parse_binary_model(blob, readonly=True)
        return surface.read_part(model, 0)[2:4]

    versions = []
    for folder, digest in EAR_BASELINES.items():
        blob = (root / folder / stage.MODEL).read_bytes()
        if hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError(f"{folder} 귀 기준 파일이 변경됐습니다.")
        versions.append(head(blob))
    original, edited, restored = versions
    return verify_restored_ears(original[0], edited[0], restored, head(data))


def check_blink_strips(data):
    """두상 표정 검사에서 누락될 수 있는 속눈썹 부착과 개폐 중 자기 교차를 먼저 확인한다."""
    from scripts import head_lid_seal as lid

    model = blink.geometry.parse_binary_model(data, readonly=True)
    expression.motion.lash_indices(expression.motion.pose(model, np.zeros(8))[0])
    for index in lid.LASH_PARTS:
        _, prim, p, faces, _ = lid.surface.read_part(model, index)
        (target,) = prim[lid.display_glb.TARGETS]
        delta = model.read_accessor_values(target[lid.geometry.VERTEX_POSITION_FIELD])
        for fraction in np.linspace(0, 1, 21):
            report = lid.topology.self_intersections(p + fraction * delta, faces)
            if report["count"]:
                raise ValueError(f"속눈썹 부품 {index} 폐안 {fraction:.0%} 자기 교차")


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
    expression.check_motion(poses)
    return mean


def verify_head_pairs(data):
    """등록 전 최종 평가와 같은 기준으로 반사 대응의 유일성과 면 방향을 검사한다."""
    from scripts.assess_modeling_head import SYMMETRY_ERRORS
    from workflow.domains.modeling_studio import contacts, section_review, surface

    model = blink.geometry.parse_binary_model(data, readonly=True)
    head = contacts.geometry(model)[0]
    report = section_review.symmetry(*head, surface.REFLECTION, surface.PAIR_TOLERANCE)
    if any(report[key] for key in SYMMETRY_ERRORS):
        raise ValueError(f"두상 대칭 대응 검사 실패 {report}")


def inspect_candidate(root, source, before, data, temp, workers):
    """등록과 벤치마크에서 같은 검사를 실행한다. 이 단계에서는 등록부를 변경하지 않는다."""
    verify_head_pairs(data)
    views, _, _ = ear.inputs(root, source)
    expression.review(data, views, temp / POSE_DIR, workers=workers)
    blink.run(root, source, temp / POSE_DIR, temp / VIEW_DIR)
    edges.run(root, source, before, temp / POSE_DIR, temp / EDGE_DIR)
    return validate(
        json.loads((temp / VIEW_DIR / blink.REPORT).read_text()),
        json.loads((temp / POSE_DIR / expression.REPORT).read_text()),
    )


def run(root, source, before, candidate, revision, *, workers=1):
    out = root / (stage.REVISION_PREFIX + revision)
    key = KEY_PREFIX + revision
    if (
        not work.ALLOWED.fullmatch(f"{out.name}/{stage.MODEL}")
        or out.exists()
        or key in work.entries(root)
    ):
        raise ValueError("미사용 검수 리비전을 지정하세요.")
    data = (candidate / stage.MODEL).read_bytes()
    check_project_ears(root, data)
    check_blink_strips(data)
    with tempfile.TemporaryDirectory(dir=root) as folder:
        temp = Path(folder)
        mean = inspect_candidate(root, source, before, data, temp, workers)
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
    parser.add_argument("--workers", type=int, default=expression.MAX_WORKERS)
    run(**vars(parser.parse_args()))
