"""원화·깊이·시점 세 파일로 r27.114의 검수 경로를 재현한다."""

import hashlib
from time import perf_counter

from . import (
    ear_consensus,
    fresh_finished,
    fresh_landmarks,
    helix_crown,
    jaw_fairing,
    jaw_inset,
)

STAGE = "freshConsensus"
REVISION = "r27.114"
RESULT_HASH = "1823e76104000422d9aa4d770e36fd3b055094f31f822fc18b81293f42d174fb"
# r27.110과 r27.113은 현재 경로에 합쳐지지 않은 비교 실험이다.
STEPS = (
    (helix_crown, "r27.109", jaw_fairing.DIGEST),
    (jaw_fairing, "r27.111", jaw_inset.DIGEST),
    (jaw_inset, "r27.112", ear_consensus.DIGEST),
    (ear_consensus, REVISION, RESULT_HASH),
)


def rebuild(reference, archive, *, camera: bytes):
    """중간 GLB를 등록하지 않으며 각 단계의 출력이 다르면 다음 단계 전에 중단한다."""
    start = perf_counter()
    blob, report = fresh_landmarks.rebuild(reference, archive, camera=camera)
    for tool, revision, expected in STEPS:
        options = (
            {"camera": camera, "archive": archive.read_bytes()}
            if tool is ear_consensus
            else {}
        )
        blob, changes = tool.apply_generated(blob, strength=1.0, **options)
        digest = hashlib.sha256(blob).hexdigest()
        if digest != expected:
            raise ValueError(f"{revision} {tool.STAGE} 결과가 검수 기준과 다릅니다.")
        report["stages"].append(
            {
                "stage": tool.STAGE,
                "sha256": digest,
                "elapsed": perf_counter() - start,
                "deformation": changes["deformation"],
            }
        )
        report[fresh_finished.PARAMETERS][tool.STRENGTH] = changes[tool.STRENGTH]
    return blob, report
