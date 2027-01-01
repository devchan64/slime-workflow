"""고정 기준과 검수본을 비교한다. 임계값 실험은 채택 판정을 바꾸지 않는다."""

import argparse
import json
from pathlib import Path
from workflow.domains.modeling_studio import (
    facial_detail as detail,
    head_assessment,
    jaw_limits,
    replay_jaw,
    geometry,
    surface,
    contract,
    work_review,
    replay_review,
    trial_review,
)
from scripts.review_modeling_iris import fixed_views


def run(root, key):
    entries = work_review.entries(root)
    base = entries[detail.BASE]
    candidate = entries[key]
    views = fixed_views(root, base)
    if base[work_review.MODEL]["sha256"] != detail.DIGEST or views != fixed_views(
        root, candidate
    ):
        raise ValueError("기준 두상 또는 검수 카메라를 확인하세요.")

    def measure(item):
        blob = work_review.read_asset(root, item, work_review.MODEL)
        metrics = detail.measure(blob, views)
        points, faces = surface.read_part(
            geometry.parse_binary_model(blob, readonly=True), 0
        )[2:4]
        jaw = replay_jaw.measure(points, faces, root / trial_review.INPUTS)
        return metrics, jaw_limits.assess(
            jaw, metrics["patches"][jaw_limits.UNDER_CHIN]["p95Mm"]
        )

    before, base_jaw = measure(base)
    after, candidate_jaw = measure(candidate)
    return dict(
        baseline=detail.BASE,
        baselineHash=detail.DIGEST,
        reviewId=key,
        sha256=candidate[work_review.MODEL]["sha256"],
        inputs=replay_review._fingerprints(root / trial_review.INPUTS),
        original=dict(
            parts=head_assessment.PARTS,
            checks=head_assessment.CHECKS,
            minimumGrade="B",
            meanIoU=contract.SILHOUETTE_TARGET_IOU,
        ),
        before=before,
        after=after,
        jawScreen=dict(before=base_jaw, after=candidate_jaw),
        experiment=detail.regressions(before, after),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("review")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = run(args.project.resolve(), args.review)
    with args.output.open("x") as stream:
        json.dump(data, stream, allow_nan=False, indent=2)
