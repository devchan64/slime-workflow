"""원화 입력 세 파일만으로 광대·볼·턱선까지 포함한 두상을 재현한다."""

import hashlib
from time import perf_counter

from . import cheek_volume, fresh_finished, jaw_balance

STAGE = "freshBalanced"
RESULT_HASH = "c119c72f8aa6ebd3442f2933ca8a149ee2c3bf958ab37e34d9dbb3af92054b62"


def rebuild(reference, archive):
    """중간 검수본을 읽거나 저장하지 않는다. 단계별 출력이 다르면 등록 전에 중단한다."""
    start = perf_counter()
    blob, report = fresh_finished.rebuild(reference, archive)
    for tool, expected in (
        (cheek_volume, jaw_balance.DIGEST),
        (jaw_balance, RESULT_HASH),
    ):
        blob, changes = tool.apply_generated(blob, 1.0)
        digest = hashlib.sha256(blob).hexdigest()
        if digest != expected:
            raise ValueError(f"{tool.STAGE} 조형 결과가 검수 기준과 다릅니다.")
        report["stages"].append(
            dict(
                stage=tool.STAGE,
                sha256=digest,
                elapsed=perf_counter() - start,
                deformation=changes["deformation"],
            )
        )
        report[fresh_finished.PARAMETERS][tool.STRENGTH] = changes[tool.STRENGTH]
    return blob, report
