"""정면 적층 두상 10부품의 확장 표정·시선·연속 폐안 검사와 채색 시선 비교표."""

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from scripts import assess_modeling_head as assessment
from scripts import head_material_review as materials
from workflow.domains.modeling_studio import (
    blink_clearance,
    geometry,
    work_review,
)
from workflow.domains.modeling_studio import face_motion_review as motion

SEGMENTS = (
    blink_clearance.SEGMENT,
    motion.GAZE_BLINK,
    motion.STUDIO_CYCLE,
    motion.ALL_SEGMENTS,
)
SUMMARY = "summary.json"
CHART = "gaze.png"
PARTIAL_SUFFIX = ".partial"


def chart(model, views, pivots):
    _, faces, _, colors, labels = materials.assemble(model)
    panels = []
    for label, (left, right, blink) in motion.gaze_cases(pivots):
        params = np.zeros(8)
        params[4:6] = blink
        parts, _ = motion.pose(model, params, eye_angles=(left, right))
        p = np.vstack([vertices for vertices, _ in parts]) * 1000
        n = materials.blink.modeling.calculate_vertex_normals(p, faces)
        gray, tint, *_ = materials.render((p, faces, n, colors, labels), views, 0)
        panel = Image.fromarray(np.hstack([a[145:235, 92:322] for a in (gray, tint)]))
        ImageDraw.Draw(panel).text(
            (3, 1), label, fill="white", stroke_width=1, stroke_fill="black"
        )
        panels.append(np.asarray(panel))
    return Image.fromarray(np.vstack(panels))


def summarize(reports, digest, pivots):
    full = reports[motion.ALL_SEGMENTS]
    studio = reports[motion.STUDIO_CYCLE]
    gaze = reports[motion.GAZE_BLINK]
    clearance = reports[blink_clearance.SEGMENT]
    if (
        clearance["sourceHash"] != digest
        or not clearance["passed"]
        or len(clearance["bounds"]) != 6
        or any(
            b["unresolved"] or not b["lowerBoundMm"] > 0 for b in clearance["bounds"]
        )
    ):
        raise ValueError("연속 폐안 간격 검사 실패")
    gaps = [
        assessment.validate_samples(full, digest),
        assessment.validate_samples(studio, digest, segment=motion.STUDIO_CYCLE),
        assessment.validate_gaze(gaze, digest, pivots),
    ]
    return {
        **assessment.motion_coverage(full, studio, gaze),
        "sourceHash": digest,
        "minSampleMm": min(gaps),
        "blinkLowerBoundMm": min(b["lowerBoundMm"] for b in clearance["bounds"]),
        "maxEyeErrorMm": max(max(row["eyeErrorMm"]) for row in gaze["samples"]),
    }


def load_segments(out, review_id, digest):
    """중단된 동일 검수본의 구간만 읽고 최종 판정은 summarize에서 다시 한다."""
    if not out.is_dir() or (out / SUMMARY).exists():
        raise ValueError("미완료 검사 폴더만 재개할 수 있습니다.")
    reports = {}
    for key in SEGMENTS:
        path = out / f"{key}.json"
        if path.exists():
            report = json.loads(path.read_text())
            if (
                report.get(work_review.FIELD) != review_id
                or report.get(motion.SEGMENT) != key
                or report.get("sourceHash") != digest
            ):
                raise ValueError("기존 검사와 모델 또는 구간이 다릅니다.")
            reports[key] = report
    return reports


def inspect_segment(root, review_id, out, key):
    """각 구간의 완료 파일만 남겨 다른 구간이 실패해도 재개할 수 있다."""
    request = {work_review.FIELD: review_id, motion.SEGMENT: key}
    if key != blink_clearance.SEGMENT:
        request.update(fullHead=True, workers=motion.MAX_WORKERS)
    result = motion.run(root, request)
    path = out / f"{key}.json"
    temp = path.with_suffix(PARTIAL_SUFFIX)
    temp.write_text(json.dumps(result, indent=2))
    temp.replace(path)
    return result


def complete_segments(root, review_id, out, reports, concurrent):
    pending = [key for key in SEGMENTS if key not in reports]
    if concurrent and len(pending) > 1:
        with ThreadPoolExecutor(max_workers=len(pending)) as pool:
            jobs = {
                key: pool.submit(inspect_segment, root, review_id, out, key)
                for key in pending
            }
            reports.update({key: job.result() for key, job in jobs.items()})
    else:
        for key in pending:
            reports[key] = inspect_segment(root, review_id, out, key)


def run(root, source, review_id, out, *, resume=False, concurrent=False):
    data = work_review.read_asset(
        root, work_review.entries(root)[review_id], work_review.MODEL
    )
    model = geometry.parse_binary_model(data, readonly=True)
    _, pivots = motion.pose(model, np.zeros(8))
    views = materials.blink.ear.inputs(root, source)[0]
    if resume:
        reports = load_segments(out, review_id, hashlib.sha256(data).hexdigest())
    else:
        out.mkdir(exist_ok=False)
        reports = {}
    complete_segments(root, review_id, out, reports, concurrent)
    chart(model, views, pivots).save(out / CHART)
    result = summarize(reports, hashlib.sha256(data).hexdigest(), pivots)
    (out / SUMMARY).write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("source", type=Path)
    parser.add_argument("review_id")
    parser.add_argument("out", type=Path)
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--concurrent", action="store_true")
    run(**vars(parser.parse_args()))
