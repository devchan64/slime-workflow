"""한쪽 귀의 구조별 원화 검수를 외곽·내부 등급에 반영한다."""

from . import head_assessment as head

FIELD = "earEvidence"
OUTER = "earOuter"
INNER = "earInner"
# 슬롯은 정합된 원화의 순서다. 쿼터뷰의 실제 각도를 가정하지 않는다.
REQUIRED = {
    OUTER: {
        "outline": (0, 2, 1, 3, 4),
        "helix": (0, 2, 1, 3),
        "lobule": (0, 2, 1, 3, 4),
        "root": (2, 3, 4),
        "rearVolume": (3, 4),
    },
    INNER: {"antihelix": (2, 1), "tragus": (2, 1), "concha": (2, 1)},
}
GRADE = "grade"
NOTE = "note"
FORM = "form"
MONO = "mono"
SECTION = "section"
CONTOUR = "contour"
PROOFS = (MONO, SECTION, CONTOUR)


def assess(evidence):
    """표식 누락이나 가림은 보류한다. C는 다른 시점이나 단면으로 확인한 경우에만 확정한다."""
    parts = {name for group in REQUIRED.values() for name in group}
    if not isinstance(evidence, dict) or evidence.keys() - parts:
        raise ValueError("귀 검수 부위를 확인하세요.")
    grades = {}
    missing = {}
    rework = []
    for group, rules in REQUIRED.items():
        results = []
        for name, slots in rules.items():
            rows = evidence.get(name, {})
            if not isinstance(rows, dict) or rows.keys() - set(map(str, slots)):
                raise ValueError("귀 검수 시점이 올바르지 않습니다.")
            valid = []
            for slot in slots:
                row = rows.get(str(slot))
                if row is None:
                    missing.setdefault(name, []).append(slot)
                    continue
                if (
                    not isinstance(row, dict)
                    or row.get(GRADE) not in head.GRADES
                    or row.get(FORM) not in PROOFS
                    or not isinstance(row.get(NOTE), str)
                    or not row[NOTE].strip()
                ):
                    raise ValueError(
                        "귀 검수에는 원화 대비 형상 근거와 등급이 필요합니다."
                    )
                valid.append(row)
            failures = [row for row in valid if row[GRADE] == head.REWORK]
            if failures:
                if len(failures) >= 2 or any(row[FORM] == SECTION for row in failures):
                    rework.append(name)
                    results.append(head.REWORK)
                else:
                    missing.setdefault(name, [])
            elif len(valid) == len(slots) and not any(
                row[FORM] == MONO for row in valid
            ):
                missing.setdefault(name, [])
            elif len(valid) == len(slots):
                results.extend(row[GRADE] for row in valid)
        if head.REWORK in results:
            grades[group] = head.REWORK
        elif not missing.keys() & rules.keys():
            grades[group] = max(results, key=head.GRADES.index)
    return {
        "grades": grades,
        "pending": missing,
        "rework": rework,
        "passed": len(grades) == len(REQUIRED) and not rework,
    }


def restrict(grades, details):
    """기존 단색·육안 종합 판정을 상향하지 않고 구조 검수 누락과 퇴행만 반영한다."""
    result = grades.copy()
    for key in REQUIRED:
        grade = details["grades"].get(key)
        if head.REWORK in (grade, result.get(key)):
            result[key] = head.REWORK
        elif grade is None:
            result.pop(key, None)
        elif key in result:
            result[key] = max(result[key], grade, key=head.GRADES.index)
    return result
