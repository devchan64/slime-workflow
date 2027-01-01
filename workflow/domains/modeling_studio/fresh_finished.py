"""r27.1의 입력 세 파일에서 중간 검수본 없이 r27.93을 재생성한다."""

import hashlib
from time import perf_counter
from . import fresh_ear, fresh_face, rear_ear, replay_ear_relief

STAGE = "freshFinished"
EAR_STRENGTHS = (0.7, 0.85, 0.35)
REAR_STRENGTH = 1.0
RESULT_HASH = "6019b909edc0f111031be886285a512af88082aba19e37907829c138d5d9c3c8"
PARAMETERS = "finishParameters"


def rebuild(reference, archive):
    """각 조형 직후 해시를 대조한다. 불일치한 결과는 검수 등록으로 넘기지 않는다."""
    start = perf_counter()
    face, report = fresh_face.rebuild(reference, archive)
    ear, _ = fresh_ear.apply_generated(face, EAR_STRENGTHS)
    del face
    digest = hashlib.sha256(ear).hexdigest()
    if digest != rear_ear.DIGEST:
        raise ValueError("원화 단독 귀 조형 결과가 r27.92와 다릅니다.")
    report["stages"].append(
        dict(stage=fresh_ear.STAGE, sha256=digest, elapsed=perf_counter() - start)
    )
    finished, _ = rear_ear.apply_generated(ear, REAR_STRENGTH)
    if hashlib.sha256(finished).hexdigest() != RESULT_HASH:
        raise ValueError("귀 뒷면 평활 결과가 r27.93과 다릅니다.")
    report["stages"].append(
        dict(stage=rear_ear.STAGE, sha256=RESULT_HASH, elapsed=perf_counter() - start)
    )
    report[PARAMETERS] = dict(zip(replay_ear_relief.FIELDS, EAR_STRENGTHS, strict=True))
    report[PARAMETERS][rear_ear.STRENGTH] = REAR_STRENGTH
    return finished, report
