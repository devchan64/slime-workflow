"""r27.262에서 전면 윤곽과 뿌리를 보존하고 윗속눈썹의 깊이만 보정한다."""

from hashlib import sha256

import numpy as np

from scripts import head_eye_camera as camera
from scripts import head_liner_fit as liner

SOURCE_HASH = "650514a296f464fb8fedf286d9963b0710bc9dd2604a8c05c06f4ee9da7d88e0"
DEPTH_MM = np.array(
    [
        0.0,
        -1.0481810082554288,
        -0.18266706174013692,
        0.13169526421730526,
        -0.47092598234922467,
        -1.6,
    ]
)


def coefficients(amount_mm):
    if not 0 < amount_mm <= 1.6:
        raise ValueError("속눈썹 끝단 후퇴량은 0 초과 1.6mm 이하입니다.")
    return np.r_[np.zeros(12), DEPTH_MM * (amount_mm / 1.6)]


def build(data, amount_mm):
    if sha256(data).hexdigest() != SOURCE_HASH:
        raise ValueError("r27.262 두상을 확인하세요.")
    return liner._apply_strip(data, coefficients(amount_mm))


def compare_reports(before, after):
    """제어점이 같고 양쪽 기준점 검증에 성공한 시점만 비교한다."""
    result = []
    for slot in camera.SLOTS:
        a, b = before[slot], after[slot]
        valid = (
            all(row["validation"]["accepted"] for row in (a, b))
            and a["target"] == b["target"]
            and a["source"] == b["source"]
        )
        row = {"slot": slot, "comparable": valid}
        if valid:
            row["before"] = [sample["liner"] for sample in a["validated"]]
            row["after"] = [sample["liner"] for sample in b["validated"]]
        result.append(row)
    return result


def compare(root, views, data, blob):
    trial = liner.ear.review.trial
    with np.load(
        root / trial.INPUTS / trial.DEPTH / trial.head_sheet.ARCHIVE
    ) as archive:
        masks = archive[trial.MASK].astype(bool)
    reports = []
    for payload in (data, blob):
        model = liner.geometry.parse_binary_model(payload, readonly=True)
        parts = [
            liner.surface.read_part(model, i)[2:4]
            for i, _ in enumerate(model.collect_mesh_parts())
        ]
        report = {}
        for slot in camera.SLOTS:
            indices = [i for i, (s, _) in enumerate(camera.eye.CROPS) if s == slot]
            _, report[slot] = camera.warp_review(
                parts, views, slot, indices, masks[slot]
            )
        reports.append(report)
    return compare_reports(*reports)
