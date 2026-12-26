"""에셋 저장소의 맵 YAML을 요청마다 검증해 검수 화면 데이터로 해석한다."""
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

from slime_engine.geometry import BLOCKED, COLUMNS, ROWS, point, rectangle_cells
from slime_engine.layout import CENTER, CONNECTIONS, DIRECTION, EAST, NORTH, SOUTH, TARGET, WEST, edge_position

CURRENT_REVIEW_DATABASE_BUNDLE = ContextVar('review_database_bundle',default=None)
CURRENT_REVIEW_ASSET_SOURCE = ContextVar('review_asset_source',default=False)
import yaml
from workflow.common.map_tile_assets import registry_read_scope, load_registered_tiles, resolve_registered_asset

START_POINT = 'startPoint'
MAP_CITY_TERRAIN_CODES = dict(d='dry-soil-branches',s='stone',g='grass',p='paving',w='water',h='shallow-water',q='deep-water',r='reed-bed',v='gravel',b='boulder')
MAP_BLOCKED_TERRAIN_NAMES = {'water','wall','boulder','tree-base','cactus','shallow-water','deep-water'}
MAP_SOURCE_BLOCK_HEIGHT = 60
EDGE_OFFSET = 'edgeOffset'
FIELD_WAYPOINT_PATH = 'field_waypoints/{}.yaml'
GUARD_CENTERS = 'guardCenters'
GUARD_CITIES = 'cities'
GUARD_STYLES = 'styles'



def normalize_field_surface_data(current_map_record):
    """현행 원본의 고도 문자열을 숫자 격자로 전달하고 폐기된 연결은 거절한다."""
    current_height_rows = current_map_record['elevations']
    if len(current_height_rows) != current_map_record['rows']:
        raise ValueError('필드 고도 행 수 오류')
    current_normalized_rows = []
    current_legacy_rows = all(isinstance(current_height_row,str) for current_height_row in current_height_rows)
    current_numeric_rows = all(isinstance(current_height_row,list) for current_height_row in current_height_rows)
    if not (current_legacy_rows or current_numeric_rows):
        raise ValueError('고도 행은 문자열 또는 정수 배열로 통일해야 합니다.')
    for current_height_row in current_height_rows:
        if len(current_height_row)!=current_map_record['columns']:
            raise ValueError('필드 고도 행 길이 오류')
        if current_legacy_rows:
            if any(current_height_code not in '0123456789' for current_height_code in current_height_row):
                raise ValueError('기존 고도 문자열은 0~9만 허용합니다. 10~20은 정수 배열을 사용하세요.')
            current_height_row = [int(current_height_code) for current_height_code in current_height_row]
        if any(type(current_height_value) is not int or not 0<=current_height_value<=20 for current_height_value in current_height_row):
            raise ValueError('필드 고도는 0~20 정수여야 합니다.')
        current_normalized_rows.append(list(current_height_row))
    current_map_record['elevations'] = current_normalized_rows
    if current_map_record.get('terrainMovementVersion') != 2:
        raise ValueError('맵 검수 원본은 지형 이동 버전 2여야 합니다.')
    if current_map_record.get('elevationTiles') or current_map_record.get('ramps'):
        raise ValueError('맵 검수 원본은 폐기된 계단·경사로 연결을 허용하지 않습니다.')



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
    if os.environ.get('SLIME_CONTENT_STORAGE')=='database' and current_database_bundle is None and not current_asset_only:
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
        current_property_catalog = read_registered_map_data('sprite-display-properties.yaml', source_provenance_records, (asset_root_directory, registered_asset_records))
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
        'kind':'town' if current_map_name in current_city_names else 'field','path':'/management/map-assets/maps/'+current_map_name}
        for current_map_name in current_map_names]


@contextmanager
def open_registered_map_source_snapshot():
    """에셋 등록부와 맵 잠금이 같은 조회 동안 바뀌지 않았는지 확인한다."""
    from workflow.domains.map_assets.source_consistency import inspect_hermes_map_sources
    current_assets_root,_=load_registered_tiles()
    current_registry_path=RegistrationEdit.open(current_assets_root)
    current_backend_lock=resolve_map_consumer_lock(current_assets_root)
    if inspect_hermes_map_sources(current_assets_root,current_backend_lock).get('status')!='matched':
        raise ValueError('맵 원본·등록부·백엔드 잠금의 일치를 확인할 수 없습니다.')
    current_metadata_bytes=(current_registry_path.read_bytes(),current_backend_lock.read_bytes())
    current_context_token=CURRENT_REVIEW_ASSET_SOURCE.set(True)
    try:
        yield
        if (inspect_hermes_map_sources(current_assets_root,current_backend_lock).get('status')!='matched'
                or (current_registry_path.read_bytes(),current_backend_lock.read_bytes())!=current_metadata_bytes):
            raise ValueError('맵 원본·등록부·백엔드 잠금이 조회 중 변경되었습니다.')
    finally:
        CURRENT_REVIEW_ASSET_SOURCE.reset(current_context_token)


def load_review_map_menu():
    """등록된 인덱스·이름을 DB 연결 없이 읽는다."""
    with open_registered_map_source_snapshot():
        return build_registered_map_menu()


def validate_review_bundle_map_sources(current_database_bundle):
    """DB 검수 문서를 등록 원본과 비교해 다른 맵을 같은 화면에 표시하지 않는다."""
    from workflow.domains.map_assets.source_consistency import inspect_hermes_map_sources
    current_asset_root,current_asset_records=load_registered_tiles()
    current_backend_lock=resolve_map_consumer_lock(current_asset_root)
    current_document_records=current_database_bundle.get('documents') if isinstance(current_database_bundle,dict) else None
    if not isinstance(current_document_records,dict) or not current_document_records:
        raise ValueError('맵 검수 DB 문서가 없습니다.')
    if inspect_hermes_map_sources(current_asset_root,current_backend_lock).get('status')!='matched':
        raise ValueError('맵 원본·등록부·백엔드 잠금의 일치를 확인할 수 없습니다.')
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
        if current_published_ledger is not None and current_relative_name != 'sprite-display-properties.yaml':
            current_published_document = current_published_ledger[0].get(current_relative_name)
            if canonical_map_bytes(current_published_document) != current_database_json.encode():
                raise ValueError('편집 문서가 발행된 맵 원장과 다릅니다: ' + current_relative_name)
    if current_published_ledger is not None and (current_asset_root/'ledger/manifest.yaml').read_bytes() != current_published_ledger[2]:
        raise ValueError('검수 중 맵 원장이 변경되었습니다.')
    if inspect_hermes_map_sources(current_asset_root,current_backend_lock).get('status')!='matched':
        raise ValueError('맵 원본·등록부·백엔드 잠금이 검수 중 변경되었습니다.')


@registry_read_scope()
def load_registered_map_review(map_identifier_value):
    """검수 데이터와 이미지 참조는 등록 에셋 원본을 사용한다."""
    with open_registered_map_source_snapshot():
        return build_registered_map_review(map_identifier_value)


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


def build_registered_map_review(map_identifier_value):
    current_source_catalog = load_registered_tiles()
    current_city_identifiers, current_map_identifiers = load_review_map_identifiers(current_source_catalog)
    if map_identifier_value not in current_map_identifiers: raise ValueError('검수 대상 맵 ID가 아닙니다.')
    source_provenance_records = []
    read_map_source_data = lambda relative_source_path: read_registered_map_data(relative_source_path,source_provenance_records,current_source_catalog)
    current_name_record = read_map_source_data('map_names/'+map_identifier_value+'.yaml')
    if map_identifier_value not in current_city_identifiers:
        current_map_record = read_map_source_data('terrain/maps/'+map_identifier_value+'.yaml')
        normalize_field_surface_data(current_map_record)
        # 기존 응답의 빈 연결 필드는 클라이언트 계약 호환을 위해 유지한다.
        current_map_record.update(terrainMovementVersion=2, ramps=[], elevationTiles=[])
        from workflow.domains.map_assets.terrain_ambient import validate_terrain_ambient_tint
        validate_terrain_ambient_tint(current_map_record)
        current_map_record['safeTown'] = False
        current_field_tile_data = read_map_source_data('field_tiles/'+map_identifier_value+'.yaml')
        current_map_record['terrainRows'] = current_field_tile_data['rows']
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
        current_map_record['terrainCodes'] = read_map_source_data('field_tiles/codes.yaml')
        current_map_record.update(read_map_source_data('map_spawns/'+map_identifier_value+'.yaml'))
        current_map_record['buildings'] = []
        from workflow.common.guard_center_assets import load_guard_center_visuals
        current_guard_catalog,current_guard_provenance = load_guard_center_visuals(current_source_catalog)
        current_map_record['guardCenterProvenance'] = current_guard_provenance
        current_map_record[GUARD_CENTERS] = []
        current_map_record[CONNECTIONS] = []
        waypoints = read_map_source_data(FIELD_WAYPOINT_PATH.format(map_identifier_value))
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
        current_map_record['blocked'] = [dict(column=current_position[0],row=current_position[1]) for current_position in current_map_record['blocked']]
    else:
        current_map_record = read_map_source_data('city_layouts/'+map_identifier_value+'.yaml')
        current_map_record['safeTown'] = True
        current_map_record['terrainCodes'] = MAP_CITY_TERRAIN_CODES
        current_map_record['blocked'] = []
        for current_building_record in current_map_record['buildings']:
            if current_building_record.get('kind', 'facility') == 'residence':
                if current_building_record.get('facilityId') is not None: raise ValueError('일반 주택에는 시설 ID를 지정할 수 없습니다.')
                current_building_record['facilityKind'] = 'residence'
            else:
                if current_building_record.get('kind', 'facility') != 'facility': raise ValueError('등록되지 않은 건물 용도')
                current_building_record['facilityKind'] = current_building_record['facilityId'].rsplit('-',1)[-1]
                if current_building_record['facilityKind'] not in {'guild','bookshop','inn','workshop','market'}: raise ValueError('등록되지 않은 건물 종류')
            cells = rectangle_cells(current_building_record[BUILDING_ORIGIN],
                                    current_building_record[BUILDING_WIDTH], current_building_record[BUILDING_HEIGHT])
            current_map_record[BLOCKED].extend(dict(column=x, row=y) for x, y in cells)
    for current_connection_record in current_map_record.get('connections',[]):
        current_connection_record['targetName'] = read_map_source_data('map_names/'+current_connection_record['target']+'.yaml')['ko']
    current_map_record.update(id=map_identifier_value,name=current_name_record['ko'],provenance=source_provenance_records)
    for current_row_index,current_terrain_row in enumerate(current_map_record['terrainRows']):
        if len(current_terrain_row)!=current_map_record['columns']: raise ValueError('맵 원본 행 길이 오류')
        for current_column_index,current_code_value in enumerate(current_terrain_row):
            if current_map_record['terrainCodes'][current_code_value] in MAP_BLOCKED_TERRAIN_NAMES:
                current_map_record['blocked'].append(dict(column=current_column_index,row=current_row_index))
    if len(current_map_record['terrainRows'])!=current_map_record['rows']: raise ValueError('맵 원본 행 수 오류')
    from workflow.common.sprite_display_properties import collect_billboard_blocked_cells
    current_existing_cells = {point(cell) for cell in current_map_record[BLOCKED]}
    current_existing_cells.update((current_column_value,current_row_value)
        for current_column_value,current_row_value in collect_billboard_blocked_cells(current_map_record.get('objects', []))
        if 0 <= current_column_value < current_map_record['columns'] and 0 <= current_row_value < current_map_record['rows'])
    current_map_record['blocked'] = [dict(column=current_column_value,row=current_row_value) for current_column_value,current_row_value in sorted(current_existing_cells)]
    current_map_record['terrainCodes'] = {current_code_value:current_terrain_name for current_code_value,current_terrain_name in current_map_record['terrainCodes'].items() if any(current_code_value in current_row_value for current_row_value in current_map_record['terrainRows'])}
    current_used_textures = {current_object_record['textureKey'] for current_object_record in current_map_record.get('objects', []) if 'textureKey' in current_object_record}
    current_used_textures.update(current_building_record['sprite']['textureKey'] for current_building_record in current_map_record.get('buildings', []) if current_building_record.get('sprite'))
    current_shared_catalog = read_map_source_data('sprite-display-properties.yaml')
    current_map_record['spriteProperties'] = {current_texture_key: current_shared_catalog[current_texture_key] for current_texture_key in current_used_textures if current_texture_key in current_shared_catalog}
    return current_map_record



def map_wall_tile_records():
    current_catalog_path = Path(__file__).resolve().parents[2]/'gui/ui/map/config/tile-catalog.yaml'
    current_tile_catalog = yaml.load(current_catalog_path.read_text(), Loader=UniqueMapSourceLoader)
    return {current_tile_record['id']:current_tile_record for current_tile_record in current_tile_catalog['tiles'] if current_tile_record['category']=='wall'}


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
