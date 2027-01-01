"""원화·깊이·시점 파일에서 검수본 r27.103까지 재현한다."""

import hashlib
from time import perf_counter

from . import (
    facial_detail,
    fresh_balanced,
    fresh_finished,
    inner_corner,
    jaw_transition,
    lid_crown,
    neck_fillet,
    socket_tone,
)

STAGE = "freshDetail"
RESULT_HASH = "8c89ee64b43db226c91164c44229ff23b5ea50ee9a49c0701b691a2f602b35ba"
STEPS = (
    (socket_tone, lid_crown.DIGEST),
    (lid_crown, facial_detail.DIGEST),
    (facial_detail, inner_corner.DIGEST),
    (inner_corner, jaw_transition.DIGEST),
    (jaw_transition, neck_fillet.DIGEST),
    (neck_fillet, RESULT_HASH),
)


def rebuild(reference, archive, *, camera: bytes):
    """눈구석 정합에는 원본 시점 데이터를 쓴다. 중간 결과가 다르면 등록 전에 중단한다."""
    start = perf_counter()
    blob, report = fresh_balanced.rebuild(reference, archive)
    for tool, expected in STEPS:
        options = dict(camera=camera) if tool is inner_corner else {}
        blob, changes = tool.apply_generated(blob, strength=1.0, **options)
        digest = hashlib.sha256(blob).hexdigest()
        if digest != expected:
            raise ValueError(f"{tool.STAGE} 조형 결과가 검수 기준과 다릅니다.")
        report["stages"].append(
            dict(stage=tool.STAGE, sha256=digest, elapsed=perf_counter() - start)
        )
        report[fresh_finished.PARAMETERS][tool.STRENGTH] = changes[tool.STRENGTH]
    return blob, report
