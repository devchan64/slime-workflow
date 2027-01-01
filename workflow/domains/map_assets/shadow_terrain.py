"""등록된 배치와 발행 맵의 고도를 대응시킨다. 누락된 참조는 평지로 대체하지 않는다."""
from pathlib import Path

from slime_engine.battlefield import EXPLICIT_LAYOUT, OBSTACLE_LAYOUT, explicit_movement_grid
from slime_engine.city import city_elevations

from workflow.domains.map_assets.editor import FIELD_TERRAIN_DIRECTORY, preview_elevations, preview_field_elevations
from workflow.domains.map_assets.placement_contract import (
    CITY_DIRECTORY, FIELD_DIRECTORY, FIELD_KIND, MAP_ROOT, MAP_SUFFIX, TOWN_KIND,
)
from workflow.domains.map_assets.map_ledger_save import BATTLEFIELD_DOCUMENT_PREFIX
from workflow.maintenance.sync_billboard_catalog import load_unique_yaml_document


def read_map(root, path):
    resolved = (root / path).resolve()
    if not resolved.is_relative_to(root):
        raise ValueError('맵 원본 경로 이탈')
    if not resolved.is_file():
        raise ValueError(f'{path} 맵 발행 파일을 찾을 수 없습니다.')
    return load_unique_yaml_document(resolved)['data']


def load_surface(root, path):
    directory = path.parent
    if (directory not in {Path(CITY_DIRECTORY), Path(FIELD_DIRECTORY), Path(BATTLEFIELD_DOCUMENT_PREFIX)}
            or path.suffix != MAP_SUFFIX):
        raise ValueError('지원하지 않는 빌보드 참조 맵입니다.')
    data = read_map(root, path)
    kind = FIELD_KIND
    if directory == Path(CITY_DIRECTORY):
        kind = TOWN_KIND
        grid = city_elevations(data)
    elif directory == Path(FIELD_DIRECTORY):
        grid = preview_field_elevations(read_map(root, Path(FIELD_TERRAIN_DIRECTORY) / path.name))
    elif data.get(OBSTACLE_LAYOUT) == EXPLICIT_LAYOUT:
        grid = explicit_movement_grid(data)[3]
    else:
        grid = preview_elevations(data, legacy_flat=True)
    return dict(id=path.stem, kind=kind, elevations=grid), data.get('objects', [])


def placement_surfaces(root, row, cache):
    """같은 요청의 맵은 한 번만 읽고, ID별 참조 건수와 좌표를 검증한다."""
    maps = {}
    directory = (root / MAP_ROOT).resolve()
    if not directory.is_relative_to(root):
        raise ValueError('맵 디렉터리 경로 이탈')
    for reference in row['maps']:
        name = reference['path']
        if not isinstance(name, str) or not Path(name).is_relative_to(MAP_ROOT):
            raise ValueError('등록된 맵 경로를 확인하세요.')
        relative = Path(name).relative_to(MAP_ROOT)
        if name in maps or Path(name).as_posix() != name:
            raise ValueError('중복 또는 잘못된 맵 참조입니다.')
        if name not in cache:
            cache[name] = load_surface(directory, relative)
        surface, objects = cache[name]
        grid = surface['elevations']
        placements = []
        seen = set()
        for item in objects:
            if item.get('textureKey') != row['texture']:
                continue
            identifier = item['id']
            x, y = item['position']['column'], item['position']['row']
            if (not isinstance(identifier, str) or not identifier or identifier in seen
                    or type(x) is not int or type(y) is not int
                    or not 0 <= y < len(grid) or not 0 <= x < len(grid[y])):
                raise ValueError(f'{name}의 배치 ID 또는 위치 오류')
            seen.add(identifier)
            placements.append(dict(id=identifier, column=x, row=y))
        if not placements or len(placements) != reference['texture_key_occurrences']:
            raise ValueError(f'{name}의 발행 배치와 등록 참조 수가 다릅니다.')
        maps[name] = dict(**surface, placements=placements)
    return maps
