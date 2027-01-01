"""원화 r27.1과 시점·깊이 입력에서 r27.108까지 중간 등록 없이 재현한다."""

import hashlib
from time import perf_counter
from . import (
    auricle_turn,
    ear_landmarks,
    fresh_detail,
    fresh_finished,
    lobule_join,
    lobule_width,
    neck_profile,
)

STAGE = "freshLandmarks"
REVISION = "r27.108"
RESULT_HASH = "5c2c29d25e5c9b652987258752607c4aff1dcf97b3def064eb6b703b5d2bcab1"
STEPS = (
    (neck_profile, lobule_join.DIGEST),
    (lobule_join, lobule_width.DIGEST),
    (lobule_width, auricle_turn.DIGEST),
    (auricle_turn, ear_landmarks.DIGEST),
    (ear_landmarks, RESULT_HASH),
)


def rebuild(reference, archive, *, camera: bytes):
    """모든 단계의 출력 해시를 확인한 뒤 검수용 GLB와 누적 시간·매개변수를 돌려준다."""
    start = perf_counter()
    blob, report = fresh_detail.rebuild(reference, archive, camera=camera)
    for tool, expected in STEPS:
        if tool is auricle_turn:
            blob, changes = tool.apply_generated(
                blob, tool.DEFAULT_ANGLE, tool.DEFAULT_BOWL
            )
            fields = (tool.ANGLE, tool.BOWL)
        else:
            blob, changes = tool.apply_generated(blob, strength=1.0)
            fields = (tool.STRENGTH,)
        digest = hashlib.sha256(blob).hexdigest()
        if digest != expected:
            raise ValueError(f"{tool.STAGE} 조형 결과가 검수 기준과 다릅니다.")
        report["stages"].append(
            dict(stage=tool.STAGE, sha256=digest, elapsed=perf_counter() - start)
        )
        report[fresh_finished.PARAMETERS].update({key: changes[key] for key in fields})
    return blob, report
