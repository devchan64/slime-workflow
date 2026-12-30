"""에셋 저장소의 맵 YAML을 요청마다 검증해 검수 화면 데이터로 해석한다."""
from workflow.domains.map_assets.editor_contract import FACILITY_KIND, RESIDENCE_KIND
from workflow.domains.map_assets.source_contract import MAP_SOURCES_MATCHED, MAP_SOURCES_MISMATCHED, SPRITE_PROPERTIES_FILENAME
from workflow.common.content_storage import uses_content_database
from workflow.common.asset_registrations import RegistrationEdit
from workflow.common.sprite_display_properties import BUILDING_HEIGHT, BUILDING_ORIGIN, BUILDING_WIDTH
from workflow.common.map_consumer_lock import resolve_map_consumer_lock
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar
import os
import hashlib
import json
from urllib.parse import urlencode

from slime_engine.battlefield import TREE_BASE
from slime_engine.terrain_costs import read_terrain_costs
from slime_engine.bridges import validate_field_bridges
from slime_engine.field import OBJECTS, tower_cells, tower_start
from slime_engine.terrain import ELEVATIONS, FIELD_BLOCKED_TILES, HEIGHT_MOVEMENT, field_blocked_cells, field_elevations
from slime_engine.city import TERRAIN_CODES as MAP_CITY_TERRAIN_CODES, TERRAIN_ROWS, city_grid
from slime_engine.geometry import BLOCKED, COLUMNS, ROWS, board_cells, point, rectangle_cells
from slime_engine.layout import CENTER, CONNECTIONS, DIRECTION, EAST, NORTH, SOUTH, TARGET, WEST, edge_position

TILE_CATALOG_PATH = 'gui/ui/map/config/tile-catalog.yaml'
WALL_TILE_CATEGORY = 'wall'
CITY_FACILITY_TYPES = {'guild', 'bookshop', 'inn', 'workshop', 'market'}

CURRENT_REVIEW_DATABASE_BUNDLE = ContextVar('review_database_bundle',default=None)
CURRENT_REVIEW_ASSET_SOURCE = ContextVar('review_asset_source',default=False)
import yaml
from workflow.common.map_tile_assets import registry_read_scope, load_registered_tiles, resolve_registered_asset

START_POINT = 'startPoint'
CHARACTER_START = 'characterStart'
SAFE_TOWN = 'safeTown'
TERRAIN_CODES = 'terrainCodes'
FIELD_CODES_PATH = 'field_tiles/codes.yaml'
MAP_BLOCKED_TERRAIN_NAMES = FIELD_BLOCKED_TILES | {TREE_BASE}
SERVER_REFERENCE_VARIABLE = 'SLIME_SERVER_REFERENCE_ROOT'
SERVER_LEDGER_DIRECTORY = 'ledger'
TERRAIN_COST_DOCUMENT = 'ledger/movement/terrain-costs.yaml'
TERRAIN_POLICY_DATA = 'data'
TERRAIN_POLICY_REVISION = 'terrainPolicySha256'
MAP_SOURCE_BLOCK_HEIGHT = 60
EDGE_OFFSET = 'edgeOffset'
FIELD_WAYPOINT_PATH = 'field_waypoints/{}.yaml'
GUARD_CENTERS = 'guardCenters'
GUARD_CITIES = 'cities'
GUARD_STYLES = 'styles'



def checked_field_elevations(data: dict) -> list[list[int]]:
    """지면과 교량을 같은 원본에서 검사한 후 편집용 고도 사본을 반환한다."""
    heights = field_elevations(data)
    validate_field_bridges(data)
    return heights


def normalize_field_surface_data(current_map_record):
    """고도와 이동 규칙을 모두 확인한 뒤 행을 교체한다. 실패한 원본은 그대로 둔다."""
    current_map_record[ELEVATIONS] = checked_field_elevations(current_map_record)


class UniqueMapSourceLoader(getattr(yaml, 'CSafeLoader', yaml.SafeLoader)):
    def construct_mapping(self, node, deep=False):
        result_mapping_value = {}
        for source_key_node,source_value_node in node.value:
            source_key_value = self.construct_object(source_key_node,deep=deep)
            if not isinstance(source_key_value,str) or source_key_value in result_mapping_value:
                raise ValueError('맵 원본 YAML 키 오류')
            result_mapping_value[source_key_value] = self.construct_object(source_value_node,deep=deep)
        return result_mapping_value


def read_registered_map_data(relative_source_path, source_provenance_records, current_source_catalog=None):
    asset_root_directory, registered_asset_records = load_registered_tiles() if current_source_catalog is None else current_source_catalog
    current_asset_only=CURRENT_REVIEW_ASSET_SOURCE.get()
    current_database_bundle=None if current_asset_only else CURRENT_REVIEW_DATABASE_BUNDLE.get()
    if uses_content_database() and current_database_bundle is None and not current_asset_only:
        from workflow.domains.map_assets.database_client import execute_content_api_request
        current_source_document=execute_content_api_request('GET','/internal/v1/content/map-document?'+urlencode({'path':relative_source_path}))
        current_source_record={'managementId':current_source_document['managementId'],'path':'assets/maps/'+relative_source_path,'source':'assets/maps/'+relative_source_path,
            'version':'database','sha256':hashlib.sha256(json.dumps(current_source_document,sort_keys=True).encode()).hexdigest()}
    else:
        current_source_path,current_source_record = resolve_registered_asset('assets/maps/'+relative_source_path,asset_root_directory,registered_asset_records,'assets/maps')
        current_source_document = yaml.load(current_source_path.read_text(),Loader=UniqueMapSourceLoader)
        if current_database_bundle is not None:
            current_database_document=current_database_bundle['documents'][relative_source_path]
            current_source_json=json.dumps(current_source_document,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':'))
            current_database_json=json.dumps(current_database_document,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':'))
            if current_source_json!=current_database_json:
                raise ValueError('DB 맵 검수 문서가 에셋 원본과 다릅니다: '+relative_source_path)
    if not isinstance(current_source_document,dict) or set(current_source_document)!={'managementId','data'} or current_source_document['managementId']!=current_source_record['managementId'] or not isinstance(current_source_document['data'],dict):
        raise ValueError('맵 원본 관리 ID·자료형 오류: '+relative_source_path)
    source_provenance_records.append(current_source_record)
    current_source_data = current_source_document['data']
    if relative_source_path.startswith(('city_layouts/', 'field_tiles/')) and ('objects' in current_source_data or 'buildings' in current_source_data):
        from workflow.common.sprite_display_properties import apply_sprite_display_properties, validate_sprite_display_properties
        current_property_catalog = read_registered_map_data(SPRITE_PROPERTIES_FILENAME, source_provenance_records, (asset_root_directory, registered_asset_records))
        apply_sprite_display_properties(current_source_data, validate_sprite_display_properties(current_property_catalog))
    return current_source_data


def load_review_map_identifiers(current_source_catalog=None):
    current_source_catalog = load_registered_tiles() if current_source_catalog is None else current_source_catalog
    current_source_records = []
    current_city_index = read_registered_map_data('city_layouts/index.yaml', current_source_records, current_source_catalog)
    current_field_index = read_registered_map_data('field_tiles/index.yaml', current_source_records, current_source_catalog)
    current_city_identifiers = tuple(current_city_index['includes']['layouts'])
    current_field_identifiers = tuple(current_field_index['includes']['maps'])
    if set(current_city_identifiers) & set(current_field_identifiers):
        raise ValueError('도시와 필드의 맵 ID가 중복되었습니다.')
    return current_city_identifiers, (*current_city_identifiers, *current_field_identifiers)


def build_registered_map_menu():
    """등록된 인덱스와 이름만 읽고 맵 본문은 불러오지 않는다."""
    current_source_catalog=load_registered_tiles()
    current_city_names,current_map_names=load_review_map_identifiers(current_source_catalog)
    return [{'id':current_map_name,'name':read_registered_map_data('map_names/'+current_map_name+'.yaml',[],current_source_catalog)['ko'],
        'kind':'town' if current_map_name in current_city_names else FIELD_MENU_KIND,'path':MAP_REVIEW_PREFIX+current_map_name}
        for current_map_name in current_map_names]


MAP_MISMATCH_EXAMPLE_LIMIT = 3


def require_matching_map_sources(asset_root: Path, consumer_lock: Path, failure_message: str) -> None:
    """조회 전후 각각 한 번 검사하고 같은 검사 결과에서 불일치 경로를 발췌한다."""
    from workflow.domains.map_assets.source_consistency import inspect_hermes_map_sources

    result = inspect_hermes_map_sources(asset_root, consumer_lock)
    if result.get('status') == MAP_SOURCES_MATCHED:
        return
    if result.get('status') == MAP_SOURCES_MISMATCHED:
        # 상세 내역이 없는 불일치도 조회를 차단하고 호출부의 오류 문구를 유지한다.
        paths = result.get('mismatched_paths')
        count = result.get('mismatched_files')
        if isinstance(paths, list) and paths and type(count) is int and count > 0:
            examples = ', '.join(paths[:MAP_MISMATCH_EXAMPLE_LIMIT])
            raise ValueError(f"{failure_message} 불일치 {count}건 중 {examples}. 맵 발행과 소비자 전달 상태를 확인하세요.")
    raise ValueError(failure_message)


@contextmanager
def open_registered_map_source_snapshot():
    """에셋 등록부와 맵 잠금이 같은 조회 동안 바뀌지 않았는지 확인한다."""
    current_assets_root,_=load_registered_tiles()
    current_registry_path=RegistrationEdit.open(current_assets_root)
    current_backend_lock=resolve_map_consumer_lock(current_assets_root)
    require_matching_map_sources(current_assets_root, current_backend_lock, '맵 원본·등록부·백엔드 잠금의 일치를 확인할 수 없습니다.')
    current_metadata_bytes=(current_registry_path.read_bytes(),current_backend_lock.read_bytes())
    current_context_token=CURRENT_REVIEW_ASSET_SOURCE.set(True)
    try:
        yield
        changed_message = '맵 원본·등록부·백엔드 잠금이 조회 중 변경되었습니다.'
        require_matching_map_sources(current_assets_root, current_backend_lock, changed_message)
        if (current_registry_path.read_bytes(), current_backend_lock.read_bytes()) != current_metadata_bytes:
            raise ValueError(changed_message)
    finally:
        CURRENT_REVIEW_ASSET_SOURCE.reset(current_context_token)


STORY_FIELD_DIRECTORY = Path('.local/story-fields')
VISIBLE_DURING_ART = 'visibleDuringArt'
STORY_PACK_PATTERN = '*.json'
MAP_REVIEW_PREFIX = '/management/map-assets/maps/'
FIELD_MENU_KIND = 'field'


def exploration_tiles(tiles):
    """기본 탐색 화면에는 특정 삽화에서만 나타나는 장식을 그리지 않는다."""
    return dict(tiles, objects=[obj for obj in tiles.get(OBJECTS, []) if VISIBLE_DURING_ART not in obj])


def story_review_fields(asset_root, registered):
    """서버 전용 지역의 지도만 조회한다. 요청 ID로 파일 경로를 만들지 않는다."""
    import re

    lock = resolve_map_consumer_lock(asset_root)
    reference = os.environ.get(SERVER_REFERENCE_VARIABLE)
    root = Path(reference) if reference and not lock.is_file() else lock.parent
    directory = root / STORY_FIELD_DIRECTORY
    fields = {}
    if directory.is_symlink():
        raise ValueError('전용 지역 디렉터리 링크 오류')
    for path in sorted(directory.glob(STORY_PACK_PATTERN)):
        if path.is_symlink() or not path.is_file():
            raise ValueError('전용 지역 파일 오류')
        raw = path.read_bytes()
        book = json.loads(raw)
        if book['story'] != path.stem or not book['places'] or not isinstance(book['fields'], dict):
            raise ValueError('전용 지역 등록 오류')
        provenance = dict(path=path.relative_to(root).as_posix(), sha256=hashlib.sha256(raw).hexdigest())
        for key, spec in book['fields'].items():
            if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', key) or key in registered or key in fields:
                raise ValueError('전용 지역 ID 오류 또는 중복')
            fields[key] = (spec, provenance)
    return fields


def load_review_map_menu(*, include_story_fields=False):
    """등록된 인덱스·이름을 DB 연결 없이 읽는다."""
    with open_registered_map_source_snapshot():
        menu = build_registered_map_menu()
        return with_story_menu(menu) if include_story_fields else menu


def with_story_menu(menu):
    """기존 검수 빌드에서도 서버 전용 필드의 추가·삭제·개명을 즉시 표시한다."""
    from workflow.common.map_tile_assets import ASSET_ROOT_VARIABLE, DEFAULT_ASSET_REPOSITORY

    root = Path(os.environ.get(ASSET_ROOT_VARIABLE, DEFAULT_ASSET_REPOSITORY)).resolve()
    registered = [row for row in menu if not row.get('storyField')]
    fields = story_review_fields(root, {row['id'] for row in registered})
    for key, (spec, _) in fields.items():
        registered.append(dict(id=key, name=spec['names']['ko'], kind=FIELD_MENU_KIND,
                               path=MAP_REVIEW_PREFIX + key, storyField=True))
    return registered


def validate_review_bundle_map_sources(current_database_bundle):
    """DB 검수 문서를 등록 원본과 비교해 다른 맵을 같은 화면에 표시하지 않는다."""
    current_asset_root,current_asset_records=load_registered_tiles()
    current_backend_lock=resolve_map_consumer_lock(current_asset_root)
    current_document_records=current_database_bundle.get('documents') if isinstance(current_database_bundle,dict) else None
    if not isinstance(current_document_records,dict) or not current_document_records:
        raise ValueError('맵 검수 DB 문서가 없습니다.')
    require_matching_map_sources(current_asset_root, current_backend_lock, '맵 원본·등록부·백엔드 잠금의 일치를 확인할 수 없습니다.')
    from workflow.common.map_ledger import read_map_ledger, canonical_map_bytes
    current_published_ledger = read_map_ledger(current_asset_root)
    for current_relative_name,current_database_document in current_document_records.items():
        if not isinstance(current_relative_name,str):raise ValueError('맵 검수 문서 경로 오류')
        current_source_path,current_source_record=resolve_registered_asset('assets/maps/'+current_relative_name,current_asset_root,current_asset_records,'assets/maps')
        current_source_document=yaml.load(current_source_path.read_bytes(),Loader=UniqueMapSourceLoader)
        if not isinstance(current_source_document,dict) or set(current_source_document)!={'managementId','data'} or current_source_document['managementId']!=current_source_record['managementId']:
            raise ValueError('등록된 맵 원본의 관리 ID 오류')
        current_source_json=json.dumps(current_source_document,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        current_database_json=json.dumps(current_database_document,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':'))
        if current_source_json!=current_database_json:
            raise ValueError('DB 맵 검수 문서가 에셋 원본과 다릅니다: '+current_relative_name)
        if current_published_ledger is not None and current_relative_name != SPRITE_PROPERTIES_FILENAME:
            current_published_document = current_published_ledger[0].get(current_relative_name)
            if canonical_map_bytes(current_published_document) != current_database_json.encode():
                raise ValueError('편집 문서가 발행된 맵 원장과 다릅니다: ' + current_relative_name)
    if current_published_ledger is not None and (current_asset_root/'ledger/manifest.yaml').read_bytes() != current_published_ledger[2]:
        raise ValueError('검수 중 맵 원장이 변경되었습니다.')
    require_matching_map_sources(current_asset_root, current_backend_lock, '맵 원본·등록부·백엔드 잠금이 검수 중 변경되었습니다.')


@registry_read_scope()
def load_registered_map_review(map_identifier_value, *, include_story_fields=False):
    """검수 데이터와 이미지 참조는 등록 에셋 원본을 사용한다."""
    with open_registered_map_source_snapshot():
        return build_registered_map_review(map_identifier_value, include_story_fields=include_story_fields)


def _preview_gate_position(board: dict, gate: dict) -> tuple[int, int]:
    """미리보기는 미등록 방향을 동쪽에 표시하되 원본 방향은 응답에 유지한다."""
    direction = gate[DIRECTION]
    if direction not in (NORTH, SOUTH, WEST, EAST):
        direction = EAST
    offset = gate[EDGE_OFFSET]
    length = board[COLUMNS] if direction in (NORTH, SOUTH) else board[ROWS]
    if offset == CENTER:
        if length <= 0:
            raise ValueError('경비센터 관문 좌표 오류')
    elif type(offset) is not int or not 0 <= offset < length:
        raise ValueError('경비센터 관문 좌표 오류')
    return edge_position(board, direction, offset)


def field_movement_policy(current_asset_root: Path, current_terrain_codes: dict) -> tuple[frozenset[str], str | None]:
    """맵 잠금 소유 서버의 비용 정책을 사용한다. 잠금이 없는 독립 환경에서는 참조본을 읽는다."""
    configured_server_root = os.environ.get(SERVER_REFERENCE_VARIABLE)
    consumer_lock = resolve_map_consumer_lock(current_asset_root)
    current_server_root = consumer_lock.parent
    if configured_server_root and not consumer_lock.is_file():
        current_server_root = Path(configured_server_root)
    try:
        current_policy_bytes = (current_server_root / TERRAIN_COST_DOCUMENT).read_bytes()
    except FileNotFoundError as error:
        if consumer_lock.is_file() or configured_server_root or (current_server_root / SERVER_LEDGER_DIRECTORY).is_dir():
            raise ValueError('서버 참조본에 지형 비용 원장이 없습니다.') from error
        return MAP_BLOCKED_TERRAIN_NAMES, None
    current_policy_document = yaml.load(current_policy_bytes, Loader=UniqueMapSourceLoader)
    if not isinstance(current_policy_document, dict) or not isinstance(current_policy_document.get(TERRAIN_POLICY_DATA), dict):
        raise ValueError('지형 비용 원장 형식 오류')
    # 나무 밑동은 편집기 전용 분류라서 서버의 지형 비용 행을 요구하지 않는다.
    current_field_tiles = set(current_terrain_codes.values()) - {TREE_BASE}
    current_cost_table = read_terrain_costs(
        current_policy_document[TERRAIN_POLICY_DATA], field_tiles=current_field_tiles, blocked_tiles=None,
        required_base_ap=None,
    )
    return current_cost_table.blocked_tiles | {TREE_BASE}, hashlib.sha256(current_policy_bytes).hexdigest()


def field_review_blocked_cells(surface: dict, *, blocked_terrain_names=MAP_BLOCKED_TERRAIN_NAMES) -> set[tuple[int, int]]:
    """지면 차단 정보는 유지하고 미리보기에서만 교량 상판을 연다."""
    return field_blocked_cells(
        surface, surface[TERRAIN_ROWS], surface[TERRAIN_CODES], blocked_tiles=blocked_terrain_names,
    )


def _annotate_building_kind(building: dict) -> None:
    """용도가 없는 기존 건물은 시설로 해석한다. 알 수 없는 시설도 오류 직전 분류값을 유지한다."""
    kind = building.get('kind', FACILITY_KIND)
    if kind == RESIDENCE_KIND:
        if building.get('facilityId') is not None:
            raise ValueError('일반 주택에는 시설 ID를 지정할 수 없습니다.')
        building['facilityKind'] = RESIDENCE_KIND
        return
    if kind != FACILITY_KIND:
        raise ValueError('등록되지 않은 건물 용도')
    building['facilityKind'] = building['facilityId'].rsplit('-', 1)[-1]
    if building['facilityKind'] not in CITY_FACILITY_TYPES:
        raise ValueError('등록되지 않은 건물 종류')


def review_character_start(surface: dict, blocked: set[tuple[int, int]]) -> dict:
    """결계 중심은 유지하고 야외 검수 인물만 서버의 귀환 칸에 배치한다."""
    start = surface[START_POINT]
    if surface[SAFE_TOWN]:
        return start.copy()
    walkable = set(board_cells(surface[COLUMNS], surface[ROWS])) - blocked
    neighbor = tower_start(point(start), walkable)
    if neighbor is None:
        raise ValueError('결계탑 주변에 귀환 가능한 칸이 없습니다.')
    return dict(column=neighbor[0], row=neighbor[1])


def build_registered_map_review(map_identifier_value, *, include_story_fields=False):
    current_source_catalog = load_registered_tiles()
    current_city_identifiers, current_map_identifiers = load_review_map_identifiers(current_source_catalog)
    source_provenance_records = []
    def read_map_source_data(path):
        return read_registered_map_data(path, source_provenance_records, current_source_catalog)

    story_fields = {}
    if map_identifier_value not in current_map_identifiers:
        if include_story_fields:
            story_fields = story_review_fields(current_source_catalog[0], current_map_identifiers)
        if map_identifier_value not in story_fields:
            raise ValueError('검수 대상 맵 ID가 아닙니다.')
        spec, provenance = story_fields[map_identifier_value]
        source_provenance_records.append(provenance)
        current_name_record = spec['names']
    else:
        current_name_record = read_map_source_data('map_names/'+map_identifier_value+'.yaml')
    if map_identifier_value not in current_city_identifiers:
        if story_fields:
            from workflow.common.sprite_display_properties import apply_sprite_display_properties, validate_sprite_display_properties
            current_map_record = spec['terrain']
            current_field_tile_data = exploration_tiles(spec['tiles'])
            properties = validate_sprite_display_properties(read_map_source_data(SPRITE_PROPERTIES_FILENAME))
            apply_sprite_display_properties(current_field_tile_data, properties)
            center = dict(column=current_map_record[COLUMNS] // 2, row=current_map_record[ROWS] // 2)
            spawn = dict(startPoint=center, safeRadius=1)
            waypoints = dict(connections=spec[CONNECTIONS])
        else:
            current_map_record = read_map_source_data('terrain/maps/'+map_identifier_value+'.yaml')
            current_field_tile_data = read_map_source_data('field_tiles/'+map_identifier_value+'.yaml')
            spawn = read_map_source_data('map_spawns/'+map_identifier_value+'.yaml')
            waypoints = read_map_source_data(FIELD_WAYPOINT_PATH.format(map_identifier_value))
        normalize_field_surface_data(current_map_record)
        # 기존 응답의 빈 연결 필드는 클라이언트 계약 호환을 위해 유지한다.
        current_map_record.update(terrainMovementVersion=HEIGHT_MOVEMENT, ramps=[], elevationTiles=[])
        from workflow.domains.map_assets.terrain_ambient import validate_terrain_ambient_tint
        validate_terrain_ambient_tint(current_map_record)
        current_map_record[SAFE_TOWN] = False
        current_map_record[TERRAIN_ROWS] = current_field_tile_data['rows']
        current_map_record['objects'] = current_field_tile_data.get('objects', [])
        from workflow.domains.map_assets.terrain_effects import validate_terrain_effect_records
        validate_terrain_effect_records(current_map_record.get('terrainEffects',[]),current_map_record['columns'],current_map_record['rows'],current_map_record['objects'])
        if current_map_record.get('terrainEffects'):
            effect_path, provenance = resolve_registered_asset(
                'assets/sprites/effects/catalog.yaml', *current_source_catalog, 'assets/sprites/effects')
            effect_catalog = yaml.load(effect_path.read_bytes(), Loader=UniqueMapSourceLoader)
            profiles = {}
            for effect in effect_catalog['effects']:
                alignment = effect.get('alignment')
                if alignment is not None:
                    texture = alignment['texture']
                    if texture in profiles:
                        raise ValueError('이펙트 정렬 텍스처 중복: ' + texture)
                    profiles[texture] = alignment
            current_map_record['effectProfiles'] = profiles
            current_map_record['effectProfileProvenance'] = provenance
        current_map_record['groundDecals'] = current_field_tile_data.get('groundDecals', [])
        from workflow.domains.map_assets.decals import validate_ground_decal_records
        validate_ground_decal_records(current_map_record['groundDecals'],current_map_record['columns'],current_map_record['rows'])
        current_map_record['groundOverrides'] = current_field_tile_data.get('groundOverrides', [])
        current_map_record['cliffOverrides'] = validate_map_cliff_overrides(current_field_tile_data.get('cliffOverrides', []),current_map_record['columns'],current_map_record['rows'])
        current_map_record['cliffTextureKey'] = validate_map_cliff_texture(current_field_tile_data.get('cliffTextureKey', 'cliff-wall'))
        current_map_record[TERRAIN_CODES] = read_map_source_data(FIELD_CODES_PATH)
        current_map_record.update(spawn)
        current_map_record['buildings'] = []
        from workflow.common.guard_center_assets import load_guard_center_visuals
        current_guard_catalog,current_guard_provenance = load_guard_center_visuals(current_source_catalog)
        current_map_record['guardCenterProvenance'] = current_guard_provenance
        current_map_record[GUARD_CENTERS] = []
        current_map_record[CONNECTIONS] = []
        for gate in waypoints[CONNECTIONS]:
            x, y = _preview_gate_position(current_map_record, gate)
            current_map_record[CONNECTIONS].append(dict(gate, column=x, row=y))
            city_id = gate[TARGET]
            if city_id not in current_city_identifiers:
                continue
            style = current_guard_catalog[GUARD_CITIES][city_id]
            current_map_record[GUARD_CENTERS].append(dict(
                cityId=city_id,
                position=dict(column=x, row=y),
                renderPosition=dict(column=max(1, min(current_map_record[COLUMNS] - 2, x)),
                                    row=max(1, min(current_map_record[ROWS] - 2, y))),
                **current_guard_catalog[GUARD_STYLES][style],
            ))
        blocked_terrain_names, _ = field_movement_policy(current_source_catalog[0], current_map_record[TERRAIN_CODES])
        blocked_cells = field_review_blocked_cells(current_map_record, blocked_terrain_names=blocked_terrain_names)
        blocked_cells.update(tower_cells(current_map_record[OBJECTS]))
    else:
        current_map_record = read_map_source_data('city_layouts/'+map_identifier_value+'.yaml')
        current_map_record[SAFE_TOWN] = True
        current_map_record[TERRAIN_CODES] = MAP_CITY_TERRAIN_CODES
        blocked_cells, _ = city_grid(current_map_record)
        for current_building_record in current_map_record['buildings']:
            _annotate_building_kind(current_building_record)
            cells = rectangle_cells(current_building_record[BUILDING_ORIGIN],
                                    current_building_record[BUILDING_WIDTH], current_building_record[BUILDING_HEIGHT])
            blocked_cells.update(cells)
    for current_connection_record in current_map_record.get('connections',[]):
        target = current_connection_record[TARGET]
        if target in story_fields:
            current_connection_record['targetName'] = story_fields[target][0]['names']['ko']
            continue
        current_connection_record['targetName'] = read_map_source_data('map_names/'+current_connection_record['target']+'.yaml')['ko']
    current_map_record.update(id=map_identifier_value,name=current_name_record['ko'],provenance=source_provenance_records)
    from workflow.common.sprite_display_properties import collect_billboard_blocked_cells
    blocked_cells.update(
        (x, y) for x, y in collect_billboard_blocked_cells(current_map_record.get('objects', []))
        if 0 <= x < current_map_record[COLUMNS] and 0 <= y < current_map_record[ROWS]
    )
    current_map_record[CHARACTER_START] = review_character_start(current_map_record, blocked_cells)
    current_map_record[BLOCKED] = [dict(column=x, row=y) for x, y in sorted(blocked_cells)]
    used_codes = set(''.join(current_map_record[TERRAIN_ROWS]))
    current_map_record[TERRAIN_CODES] = {
        code: name for code, name in current_map_record[TERRAIN_CODES].items() if code in used_codes
    }
    current_used_textures = {current_object_record['textureKey'] for current_object_record in current_map_record.get('objects', []) if 'textureKey' in current_object_record}
    current_used_textures.update(current_building_record['sprite']['textureKey'] for current_building_record in current_map_record.get('buildings', []) if current_building_record.get('sprite'))
    current_shared_catalog = read_map_source_data(SPRITE_PROPERTIES_FILENAME)
    current_map_record['spriteProperties'] = {current_texture_key: current_shared_catalog[current_texture_key] for current_texture_key in current_used_textures if current_texture_key in current_shared_catalog}
    return current_map_record



def map_wall_tile_records():
    catalog_path = Path(__file__).resolve().parents[2] / TILE_CATALOG_PATH
    catalog = yaml.load(catalog_path.read_text(), Loader=UniqueMapSourceLoader)
    return {tile['id']: tile for tile in catalog['tiles'] if tile['category'] == WALL_TILE_CATEGORY}


def validate_map_cliff_texture(current_texture_key):
    """벽면 용도로 등록된 타일만 선택한다."""
    current_wall_records = map_wall_tile_records()
    if not isinstance(current_texture_key,str) or current_texture_key not in current_wall_records:
        raise ValueError('등록되지 않은 벽면 타일: '+str(current_texture_key))
    from workflow.common.map_tile_assets import resolve_registered_tile
    current_asset_root, current_registered_records = load_registered_tiles()
    resolve_registered_tile(current_wall_records[current_texture_key]['asset'], current_asset_root, current_registered_records)
    return current_texture_key


def validate_map_cliff_overrides(current_wall_records, current_column_count, current_row_count):
    """셀별 벽면 선택의 좌표·중복·등록 재질을 검사한다."""
    if not isinstance(current_wall_records, list):
        raise ValueError('벽면 배치는 목록이어야 합니다.')
    current_seen_positions = set()
    current_validated_textures = set()
    for current_wall_record in current_wall_records:
        if not isinstance(current_wall_record, dict) or set(current_wall_record) != {'position', 'textureKey'}:
            raise ValueError('벽면 배치 필드가 올바르지 않습니다.')
        current_cell_position = current_wall_record['position']
        if not isinstance(current_cell_position, dict) or set(current_cell_position) != {'column', 'row'}:
            raise ValueError('벽면 좌표 필드가 올바르지 않습니다.')
        current_column_index, current_row_index = current_cell_position['column'], current_cell_position['row']
        if type(current_column_index) is not int or type(current_row_index) is not int or not (0 <= current_column_index < current_column_count and 0 <= current_row_index < current_row_count):
            raise ValueError('벽면 좌표가 맵 범위를 벗어났습니다.')
        current_position_pair = (current_column_index, current_row_index)
        if current_position_pair in current_seen_positions:
            raise ValueError('벽면 배치가 중복되었습니다.')
        current_seen_positions.add(current_position_pair)
        current_texture_key = current_wall_record['textureKey']
        if not isinstance(current_texture_key, str) or current_texture_key not in current_validated_textures:
            validate_map_cliff_texture(current_texture_key)
            current_validated_textures.add(current_texture_key)
    return current_wall_records
