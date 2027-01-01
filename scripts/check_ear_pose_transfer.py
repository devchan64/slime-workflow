"""동일 위상 귀 편집 전후에 모프와 스킨이 만드는 실제 변위를 대조한다."""

import hashlib

import numpy as np

from workflow.domains.modeling_studio import face_motion_review as fm
from workflow.domains.modeling_studio import geometry

TOLERANCE_MM = 0.001


def displacement_error(neutral, posed, reference_neutral, reference_posed):
    """기본 자세 조형량을 제외한 부품별 최대 동작 변화량을 mm로 기록한다."""
    errors = []
    for (a, fa), (b, fb), (c, fc), (d, fd) in zip(
        neutral, posed, reference_neutral, reference_posed, strict=True
    ):
        if not (
            a.shape == b.shape == c.shape == d.shape
            and all(np.array_equal(fa, f) for f in (fb, fc, fd))
        ):
            raise ValueError("동일한 정점 순서와 면을 가진 모델이 필요합니다.")
        delta = (b - a) - (d - c)
        if not np.isfinite(delta).all():
            raise ValueError("유한하지 않은 동작 좌표입니다.")
        errors.append(float(np.linalg.norm(delta, axis=1).max() * 1000))
    return errors


def compare(before, after):
    """전 두상의 동일 위상을 확인하고 표정 전환에서 정점별 변위 퇴행을 검사한다."""
    a, b = [geometry.parse_binary_model(raw, readonly=True) for raw in (before, after)]
    original, pivots = fm.pose(a, np.zeros(8))
    changed, new_pivots = fm.pose(b, np.zeros(8))
    if not np.array_equal(pivots, new_pivots):
        raise ValueError("안구 회전 중심이 다릅니다.")
    for (left, _), (right, _) in zip(original[1:], changed[1:], strict=True):
        if not np.array_equal(left, right):
            raise ValueError("귀 이외 독립 부품의 기본 자세가 변경됐습니다.")
    rows = []
    for label, step, params in fm.samples():
        errors = displacement_error(
            changed, fm.pose(b, params)[0], original, fm.pose(a, params)[0]
        )
        rows.append(
            {
                "segment": label,
                "step": step,
                "maxErrorMm": max(errors),
                "partErrorsMm": errors,
            }
        )
    return {
        "sourceHash": hashlib.sha256(before).hexdigest(),
        "candidateHash": hashlib.sha256(after).hexdigest(),
        "vertices": len(original[0][0]),
        "samples": rows,
        "passed": all(row["maxErrorMm"] <= TOLERANCE_MM for row in rows),
    }
