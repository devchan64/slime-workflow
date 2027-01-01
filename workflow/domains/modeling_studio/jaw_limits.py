"""r27.1 고정 414px 턱선의 잠정 수치 판정. 육안 등급과 채택은 별도다."""

from math import isfinite

# r27.102~111에서 동일 추적선을 한 번씩만 센 방향군별 중앙값.
# 순서는 평균 절대 오차(px), 최대 절대 오차(px)다.
LIMITS = {0: (0.65, 3), 1: (1.10, 4), 7: (1.10, 4), 2: (2.15, 6), 6: (2.15, 6)}
UNDER_CHIN = "underChin"
SURFACE_LIMIT_MM = 0.017


def assess(rows, residual):
    """방향별 평균과 최대값을 모두 검사한다. 표면 측정이 없으면 통과시키지 않는다."""
    indexed = {row["slot"]: row for row in rows}
    if len(indexed) != len(rows) or indexed.keys() != LIMITS.keys():
        raise ValueError("턱선 다섯 방향이 중복되거나 누락됐습니다.")
    views = []
    for slot, (mean_limit, peak_limit) in LIMITS.items():
        row = indexed[slot]
        mean, peak = row["meanAbsPx"], row["maxAbsPx"]
        if (
            not all(type(v) in (int, float) and isfinite(v) for v in (mean, peak))
            or not 0 <= mean <= peak
        ):
            raise ValueError("턱선의 평균·최대 오차를 확인하세요.")
        views.append(
            {
                "slot": slot,
                "meanAbsPx": mean,
                "maxAbsPx": peak,
                "meanLimitPx": mean_limit,
                "peakLimitPx": peak_limit,
                "passed": mean <= mean_limit and peak <= peak_limit,
            }
        )
    if residual is not None and (
        type(residual) not in (int, float) or not isfinite(residual) or residual < 0
    ):
        raise ValueError("턱 밑 표면 잔차를 확인하세요.")
    surface_passed = residual is not None and residual <= SURFACE_LIMIT_MM
    return {
        "provisional": True,
        "views": views,
        "underChinP95Mm": residual,
        "surfaceLimitMm": SURFACE_LIMIT_MM,
        "surfacePassed": surface_passed,
        "numericPassed": surface_passed and all(v["passed"] for v in views),
    }
