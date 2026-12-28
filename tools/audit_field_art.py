"""야외 필드의 현행 조감도 기록과 상대 접점을 읽기 전용으로 대조한다."""

import hashlib
import re
from collections import Counter
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
MAPS = ROOT.parent / "slime-assets/assets/maps"
FIELDS = ROOT / "baseline/field"
WORLD = "world-map.yaml"
CITIES = "city_layouts"
WAYPOINTS = "field_waypoints"
README = "README.md"
MAP_FILES = "*.yaml"
DATA, MAP_IDS, CONNECTIONS = "data", "maps", "connections"
SOURCE, TARGET, ARRIVAL = "id", "target", "targetWaypointId"
SECTION = re.compile(r"^##+ ", re.M)
ART = re.compile(r"\(([^/()\s]+-eagle-(?:eye|view)-[^/()\s]+\.(?:png|webp))\)")
DIGEST = re.compile(r"\b[0-9a-f]{64}\b")
DISCARD = re.compile(r"조감[^\n.]*폐기|폐기[^\n.]*조감")
REVIEW = "검수 중"
REGISTERED = "등록본"
MISSING = "누락"
DISCARDED = "폐기 후 공백"
FAILURE = 1


def inspect_art(folder: Path) -> tuple[str, list[str]]:
    """머리말의 현행 링크만 세고 검수 후보의 해시는 같은 파일의 이력에서 찾는다."""
    record = folder / README
    if not record.is_file():
        return MISSING, ["지역 README 없음"]
    text = record.read_text(encoding="utf-8")
    current = SECTION.split(text, maxsplit=1)[0]
    names = set(ART.findall(current))
    if not names:
        status = DISCARDED if DISCARD.search(text) else MISSING
        return status, ["현행 조감도 링크 없음"]
    errors = []
    statuses = set()
    for name in sorted(names):
        path = folder / name
        link = f"({name})"
        lines = [line for line in current.splitlines() if link in line]
        candidate = any(REVIEW in line for line in lines)
        statuses.add(REVIEW if candidate else REGISTERED)
        if not path.is_file():
            errors.append(f"{name} 파일 없음")
            continue
        if candidate and not any(DIGEST.search(line) for line in lines):
            lines = [line for line in text.splitlines() if link in line]
        hashes = {digest for line in lines for digest in DIGEST.findall(line)}
        if hashes != {hashlib.sha256(path.read_bytes()).hexdigest()}:
            errors.append(f"{name} SHA-256 누락 또는 불일치")
    return " + ".join(sorted(statuses)), errors


def check_returns(field: str, routes: dict) -> list[str]:
    """상대 접점의 ID와 귀환 대상만 확인한다. 예외는 설계 자료로 판정한다."""
    errors = []
    exits = routes[field]
    ids = Counter(route[SOURCE] for route in exits)
    for route in exits:
        source = route[SOURCE]
        arrival = route.get(ARRIVAL)
        target = route[TARGET]
        matches = [item for item in routes.get(target, []) if item[SOURCE] == arrival]
        if not source or ids[source] != 1:
            errors.append(f"출발 접점 누락 또는 중복 {source}")
        if not arrival or len(matches) != 1 or matches[0][TARGET] != field:
            errors.append(f"{source} → {target}/{arrival} 귀환 접점 확인 필요")
    return errors


def read_data(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))[DATA]


def read_routes(path: Path) -> list[dict]:
    routes = read_data(path)[CONNECTIONS]
    if not isinstance(routes, list):
        raise TypeError("접점 목록 형식 오류")
    for route in routes:
        for key in (SOURCE, TARGET):
            if not isinstance(route[key], str) or not route[key]:
                raise ValueError(f"접점 {key} 오류")
    return routes


def audit(maps: Path = MAPS, fields: Path = FIELDS) -> int:
    world = set(read_data(maps / WORLD)[MAP_IDS])
    cities = {file.stem: file for file in (maps / CITIES).glob(MAP_FILES)}
    outdoors = world.difference(cities)
    files = {file.stem: file for file in (maps / WAYPOINTS).glob(MAP_FILES)}
    routes = {}
    problems = {}
    for key in sorted(world):
        path = cities.get(key) or files.get(key)
        if not path:
            problems[key] = ["웨이포인트 원장 없음"]
            continue
        try:
            routes[key] = read_routes(path)
        except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError) as exc:
            problems[key] = [f"{path} 원장 읽기 실패 {exc}"]
    counts = Counter()
    exit_count = 0
    for key in sorted(outdoors):
        status, errors = inspect_art(fields / key)
        counts[status] += 1
        if key in routes:
            exit_count += len(routes[key])
            errors.extend(check_returns(key, routes))
        if errors:
            problems.setdefault(key, []).extend(errors)
        print(key, status, *problems.get(key, []))
    for key in sorted(problems.keys() - outdoors):
        print(key, *problems[key])
    print(f"야외 {len(outdoors)}곳, 출구 {exit_count}개", dict(counts), f"확인 필요 {len(problems)}곳")
    return FAILURE if problems else 0


if __name__ == "__main__":
    raise SystemExit(audit())
