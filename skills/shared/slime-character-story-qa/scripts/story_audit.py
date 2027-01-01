"""캐릭터 스토리 검수 기록을 읽기 전용으로 집계한다."""

import argparse
import json
import math
import re
from pathlib import Path

MIN_IMAGES = 2
NEAR_DISTANCE = 6
EXTRA_STEPS = 6
DETOUR_RATIO = 2
IMAGE_HASH = re.compile(r"[0-9a-fA-F]{64}")
IMAGES = "images"
ROUTES = "routes"
FP = "fp"
HP = "hp"
BOTH = "both"
ELAPSED = "elapsed"
BEFORE = "before"
AFTER = "after"
ID = "id"
VIOLATIONS = "violations"
UNKNOWN = "unknown"
INVALID = 2
FAILED = 1
OK = 0


def require(condition, context):
    if not condition:
        raise ValueError(f"입력 형식 또는 범위 오류 — {context}")


def records(value, context):
    require(isinstance(value, list) and value, context)
    return value


def label(value):
    return isinstance(value, str) and bool(value.strip())


def point(value):
    return isinstance(value, list) and len(value) == 2 and all(type(n) is int for n in value)


def audit_routes(data):
    """한 분기에서 지도별로 나눈 보행 구간만 합산한다. 전투와 순간 이동은 제외한다."""
    previous = None
    steps_total = minimum = maximum = 0
    estimates = []
    reviews = []
    for index, row in enumerate(records(data, ROUTES), 1):
        require(isinstance(row, list) and len(row) == 9, index)
        scene, step, field, start, end, steps, base, expected, limit = row
        require(label(scene) or type(scene) is int, index)
        require(label(step) and label(field) and point(start) and point(end), index)
        require(all(type(n) is int for n in (steps, base, limit)), index)
        require(type(expected) in (float, int) and 0 <= base <= expected <= limit, index)
        distance = sum(abs(a - b) for a, b in zip(start, end))
        require(steps >= distance, index)
        steps_total += steps
        minimum += base
        estimates.append(expected)
        maximum += limit
        if not steps:
            if previous and (field, start) != (previous[2], previous[4]):
                previous = None
            continue
        if distance <= NEAR_DISTANCE and steps >= max(distance * DETOUR_RATIO, distance + EXTRA_STEPS):
            reviews.append({"detour": row, "grid": distance, "row": index})
        if previous and previous[2:5] == [field, end, start]:
            reviews.append({"return": [previous, row], "row": index})
        previous = row
    return {"legs": len(data), "steps": steps_total, "minFP": minimum,
            "expectedFP": round(math.fsum(estimates), 6), "maxFP": maximum, "review": reviews}


def audit_images(data):
    """경로별 하한과 사건별 합집합 평균을 분리한다."""
    require(isinstance(data, dict) and data, IMAGES)
    violations = []
    all_images = set()
    total = count = 0
    for event, paths in data.items():
        require(label(event), IMAGES)
        union = set()
        for index, path in enumerate(records(paths, event), 1):
            require(isinstance(path, dict) and isinstance(path.get(IMAGES), list), (event, index))
            originals = set()
            for digest in path[IMAGES]:
                require(isinstance(digest, str) and IMAGE_HASH.fullmatch(digest), (event, index))
                originals.add(digest.lower())
            if len(originals) < MIN_IMAGES:
                violations.append({"event": event, "path": index, "unique": len(originals)})
            union.update(originals)
            count += 1
        total += len(union)
        all_images.update(union)
    return {"events": len(data), "paths": count, "unique": len(all_images),
            "eventSum": total, "mean": round(total / len(data), 4), VIOLATIONS: violations}


def named_rows(data):
    seen = set()
    for index, row in enumerate(records(data, ID), 1):
        require(isinstance(row, dict) and label(row.get(ID)) and row[ID] not in seen, index)
        seen.add(row[ID])
        yield row[ID], row


def audit_waits(data):
    """시작 포함, 끝 제외인 초 구간을 나눠 같은 자원의 중첩도 한 번만 센다."""
    results = []
    for name, row in named_rows(data):
        elapsed = row.get(ELAPSED)
        require(type(elapsed) is int and elapsed >= 0, name)
        changes = {0: [0, 0], elapsed: [0, 0]}
        for resource, key in enumerate((FP, HP)):
            require(isinstance(row.get(key), list), (name, key))
            for interval in row[key]:
                require(point(interval) and 0 <= interval[0] < interval[1] <= elapsed, (name, key))
                start, end = interval
                changes.setdefault(start, [0, 0])[resource] += 1
                changes.setdefault(end, [0, 0])[resource] -= 1
        active_fp = active_hp = previous = 0
        buckets = [0] * 4
        for time, (delta_fp, delta_hp) in sorted(changes.items()):
            bucket = int(active_fp > 0) + 2 * int(active_hp > 0)
            buckets[bucket] += time - previous
            active_fp += delta_fp
            active_hp += delta_hp
            previous = time
        other, fp, hp, both = buckets
        results.append({ID: name, ELAPSED: elapsed, "fpOnly": fp, "hpOnly": hp,
                        BOTH: both, "blocked": elapsed - other, "other": other})
    return {"intervals": results}


def unobserved(value):
    if isinstance(value, dict):
        return any(unobserved(item) for item in value.values())
    if isinstance(value, list):
        return any(unobserved(item) for item in value)
    return value is None


def audit_restore(data):
    """복원 전후 값이 동일해야 하는 관측 항목만 비교한다. 미관측은 통과시키지 않는다."""
    violations = []
    unknown = []
    checked = 0
    for name, row in named_rows(data):
        before, after = row.get(BEFORE), row.get(AFTER)
        require(isinstance(before, dict) and before and isinstance(after, dict), name)
        for key in sorted(before.keys() | after.keys()):
            require(label(key), name)
            if unobserved(before.get(key)) or unobserved(after.get(key)):
                unknown.append([name, key])
            elif json.dumps(before[key], sort_keys=True) != json.dumps(after[key], sort_keys=True):
                violations.append([name, key])
            else:
                checked += 1
    return {"matched": checked, UNKNOWN: unknown, VIOLATIONS: violations}


CHECKS = {ROUTES: audit_routes, IMAGES: audit_images, "waits": audit_waits, "restore": audit_restore}


def unique_object(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "중복 JSON 키")
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("check", choices=CHECKS)
    parser.add_argument("source", type=Path)
    args = parser.parse_args(argv)
    try:
        data = json.loads(args.source.read_text(encoding="utf-8"), object_pairs_hook=unique_object,
                          parse_constant=lambda value: require(False, value))
        result = CHECKS[args.check](data)
    except (ValueError, OSError, OverflowError) as error:
        parser.error(str(error))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if result.get(VIOLATIONS):
        return FAILED
    return INVALID if result.get(UNKNOWN) else OK


if __name__ == "__main__":
    raise SystemExit(main())
