"""두상 검수에서 형상 승인과 시점별 진단을 분리한다."""

from math import fsum, isfinite
from .head_review import VIEW_COUNT, IOU_FLOOR
from .contract import SILHOUETTE_TARGET_IOU

PARTS = ("head", "jaw", "eyes", "nose", "mouth", "earOuter", "earInner")
CHECKS = ("symmetry", "closedSurface", "selfIntersectionFree", "eyeClearance")
REWORK = "C"
GRADES = ("A", "B", REWORK)


def compare_errors(before, after):
    """동일 시점 또는 동일 창 ID로 짝지은 오차를 비교한다. 누락 시 비교를 중단한다."""
    if not before or before.keys() != after.keys():
        raise ValueError("비교 표본이 비었거나 서로 다릅니다.")
    if any(not isfinite(x) or x < 0 for row in (before, after) for x in row.values()):
        raise ValueError("오차는 유한한 음이 아닌 수여야 합니다.")
    delta = {key: after[key] - value for key, value in before.items()}
    better = [k for k, v in delta.items() if v < 0]
    worse = [k for k, v in delta.items() if v > 0]
    return dict(
        delta=delta, improved=better, regressed=worse, mixed=bool(better and worse)
    )


def assess(scores, checks, grades):
    """검사 통과 여부와 검수자가 확정한 부위 등급을 받는다. 미확정은 생략한다."""
    if len(scores) != VIEW_COUNT or not all(0 <= x <= 1 for x in scores):
        raise ValueError("8방향 IoU를 확인하세요.")
    if checks.keys() - set(CHECKS) or any(type(v) is not bool for v in checks.values()):
        raise ValueError("검사 항목과 통과 여부를 확인하세요.")
    if grades.keys() - set(PARTS) or any(v not in GRADES for v in grades.values()):
        raise ValueError("부위와 등급을 확인하세요.")
    mean = fsum(scores) / VIEW_COUNT
    failed = [k for k in CHECKS if checks.get(k) is False]
    missing = [k for k in CHECKS if k not in checks]
    pending = [k for k in PARTS if k not in grades]
    rework = [k for k in PARTS if grades.get(k) == REWORK]
    return dict(
        meanIoU=mean,
        silhouettePassed=mean >= SILHOUETTE_TARGET_IOU,
        reviewViews=[i for i, x in enumerate(scores) if x < IOU_FLOOR],
        failedChecks=failed,
        missingChecks=missing,
        pendingParts=pending,
        rework=rework,
        meetsGoal=mean >= SILHOUETTE_TARGET_IOU and not (failed or missing or pending or rework),
    )
