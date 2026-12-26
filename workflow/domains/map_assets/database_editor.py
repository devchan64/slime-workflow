"""기존 에셋 편집 계약을 DB 콘텐츠 API에 연결한다."""
import hashlib
import json
import os
import re
from pathlib import Path
from urllib.parse import urlencode, quote
from slime_engine.battlefield import (
    BLOCKED_CELLS, EXPLICIT_LAYOUT, OBSTACLE, OBSTACLE_LAYOUT, ROLE, PlacementIssue,
    explicit_grid, placement_issue, validate_spawns,
)
from slime_engine.billboard import BLOCKS_MOVEMENT, FOOTPRINT_COLUMNS, FOOTPRINT_ROWS, POSITION
from slime_engine.geometry import COLUMNS, ROWS, point
from slime_engine.terrain import ELEVATIONS
from workflow.domains.map_assets.database_client import execute_content_api_request
from workflow.domains.map_assets.editor import EDITOR_MUTABLE_FIELDS, EDITOR_STORAGE_DIRECTORY, validate_placement_override
from workflow.common.map_tile_assets import DEFAULT_ASSET_REPOSITORY
from workflow.common.sprite_display_properties import (
    TEXTURE_KEY, calculate_billboard_intersection_properties, normalize_sprite_property_precision,
)


OBJECT_ID = 'id'
SCENERY_WARNING = '통행 장식이 이동을 차단하거나 차단 칸과 겹칩니다.'
PLACEMENT_WARNINGS = {
    PlacementIssue.UNKNOWN_ROLE: '알 수 없는 전장 배치 역할입니다.',
    PlacementIssue.SCENERY_BLOCKS: SCENERY_WARNING,
    PlacementIssue.SCENERY_OVERLAP: SCENERY_WARNING,
    PlacementIssue.INVALID_LINKS: '장애물 차단 좌표의 형식·중복·배치 원점 포함 여부를 확인하세요.',
    PlacementIssue.OUTSIDE_FOOTPRINT: '장애물의 차단 칸이 점유 범위를 벗어납니다.',
    PlacementIssue.NOT_BLOCKED: '장애물의 차단 칸이 지형과 일치하지 않습니다.',
}


def load_database_editor_catalog(current_request_payload):
    if not isinstance(current_request_payload,dict) or set(current_request_payload)-{'category'}:
        raise ValueError('목록 조회에는 category만 지정하세요.')
    current_type_records=execute_content_api_request('GET','/internal/v1/content/types')['types']
    current_requested_type=current_request_payload.get('category')
    if current_requested_type is not None and current_requested_type not in current_type_records:
        raise ValueError('등록된 에셋 타입을 선택하세요.')
    current_selected_types=[current_requested_type] if current_requested_type is not None else list(current_type_records)
    current_asset_root=Path(os.environ.get('SLIME_ASSETS_ROOT',DEFAULT_ASSET_REPOSITORY)).resolve()
    current_asset_rows=[]
    current_asset_revisions={}
    for current_asset_type in current_selected_types:
        current_page_cursor=''
        while True:
            current_page_record=execute_content_api_request('GET','/internal/v1/content/billboards?'+urlencode(
                {'type':current_asset_type,'cursor':current_page_cursor,'limit':500}))
            for current_asset_record in current_page_record['assets']:
                current_image_path=(current_asset_root/current_asset_record['image']['path']).resolve()
                if not current_image_path.is_relative_to(current_asset_root):
                    raise ValueError('등록 이미지 경로 이탈')
                current_asset_revisions[current_asset_record['assetId']]=current_asset_record['revision']
                current_asset_rows.append({'texture':current_asset_record['assetId'],'name':current_asset_record['name'],
                    'category':current_asset_record['assetType'],'image':str(current_image_path),
                    'size':[current_asset_record['image']['width'],current_asset_record['image']['height']],
                    'properties':current_asset_record['properties'],'maps':current_asset_record['metadata'].get('mapReferences',[]),
                    'modeling':current_asset_record['metadata']['modeling'],'metadata':current_asset_record['metadata'].get('metadataReferences',[]),
                    'databaseRevision':current_asset_record['revision']})
            current_page_cursor=current_page_record['nextCursor']
            if current_page_cursor is None:break
    return {'revision':json.dumps(current_asset_revisions,sort_keys=True,separators=(',',':')),'assets':current_asset_rows,'storage':'database'}



def _declared_cells(record: dict) -> set[tuple[int, int]]:
    """미리보기에서 다른 배치와 대조할 좌표만 추린다. 오류 판정에는 원래 목록을 전달한다."""
    coordinates = record.get(BLOCKED_CELLS)
    if not isinstance(coordinates, list):
        return set()
    return {
        tuple(cell) for cell in coordinates
        if isinstance(cell, list) and len(cell) == 2 and all(type(axis) is int for axis in cell)
    }


def battlefield_placement_warnings(
    current_object_records, current_property_catalog, current_elevation_rows,
    *, terrain_blocked: set[tuple[int, int]] | None = None,
):
    """명시적 전장은 지형과 대조한다. 지형 정보가 없는 이전 입력만 선언 좌표로 검사한다."""
    from workflow.domains.map_assets.placement import calculate_centered_footprint_cells, validate_scenery_object_collisions

    warnings = []
    try:
        validate_scenery_object_collisions(current_object_records, current_property_catalog, current_elevation_rows)
    except ValueError as error:
        warnings.append(str(error))

    blocked = terrain_blocked
    if blocked is None:
        blocked = {cell for record in current_object_records for cell in _declared_cells(record)}
    claimed = set()
    for record in current_object_records:
        properties = current_property_catalog[record[TEXTURE_KEY]]
        footprint = calculate_centered_footprint_cells(
            point(record[POSITION]), properties[FOOTPRINT_COLUMNS], properties[FOOTPRINT_ROWS],
        )
        issue = placement_issue(record, footprint, blocked, blocks_movement=properties.get(BLOCKS_MOVEMENT, False))
        if issue is not None:
            warnings.append(f'{record[OBJECT_ID]} · {PLACEMENT_WARNINGS[issue]}')
        elif record.get(ROLE) == OBSTACLE:
            cells = _declared_cells(record)
            if cells & claimed:
                warnings.append(f'{record[OBJECT_ID]} · 다른 장애물과 차단 좌표가 중복됩니다.')
            claimed.update(cells)
    if terrain_blocked is not None:
        missing = terrain_blocked - claimed
        if missing:
            warnings.append(f'장애물 표시가 없는 전투필드 차단 칸이 {len(missing)}개 있습니다.')
    return warnings


def inspect_database_billboard_maps(current_asset_records, current_preview_changes):
    """DB 사용 맵별 스냅샷에서 변경 후 접지와 장식 간 충돌을 검사한다."""
    from workflow.domains.map_assets.placement import validate_scenery_object_collisions
    current_map_paths=set()
    for current_asset_record in current_asset_records:
        current_reference_records=current_asset_record.get('metadata',{}).get('mapReferences')
        if not isinstance(current_reference_records,list):
            raise ValueError('DB 사용 맵 목록을 확인할 수 없습니다.')
        for current_reference_record in current_reference_records:
            current_map_path=current_reference_record.get('path') if isinstance(current_reference_record,dict) else None
            if not isinstance(current_map_path,str) or not re.fullmatch(r'assets/maps/(field_tiles|city_layouts|terrain/battlefields)/[a-z][a-z0-9-]*\.yaml',current_map_path):
                raise ValueError('지원하지 않는 빌보드 사용 맵 경로입니다.')
            current_map_paths.add(current_map_path)
    current_map_warnings=[]
    active_maps_by_directory={}
    # 전장은 야외·도시용 review-bundle이 없어 개별 문서 조회 전후에 세대를 대조한다.
    battlefield_review_generation=None
    battlefield_property_document=None
    for current_map_path in sorted(current_map_paths):
        current_relative_path=current_map_path.removeprefix('assets/maps/')
        current_map_identifier=Path(current_map_path).stem
        directory=Path(current_relative_path).parent.name
        is_battlefield_document=directory=='battlefields'
        if directory not in active_maps_by_directory:
            if is_battlefield_document:
                battlefield_review_generation=execute_content_api_request('GET','/internal/v1/content/status')['generation']
            current_index_path='terrain/index.yaml' if is_battlefield_document else directory+'/index.yaml'
            index=execute_content_api_request('GET','/internal/v1/content/map-document?'+urlencode({'path':current_index_path}))
            current_index_group={'field_tiles':'maps','city_layouts':'layouts','battlefields':'battlefields'}[directory]
            entries=index['data']['includes'][current_index_group]
            current_file_prefix='battlefields/' if is_battlefield_document else ''
            if not isinstance(entries,dict) or any(filename!=current_file_prefix+identifier+'.yaml' for identifier,filename in entries.items()):
                raise ValueError('현행 맵 목록의 경로를 확인할 수 없습니다.')
            active_maps_by_directory[directory]=entries
        if current_map_identifier not in active_maps_by_directory[directory]:
            current_map_warnings.append({'map':current_map_path,'message':'현행 맵 목록 밖의 배치 참조입니다. 이 맵의 배치 영향은 검사하지 않았습니다.'})
            continue
        if is_battlefield_document:
            if battlefield_property_document is None:
                battlefield_property_document=execute_content_api_request('GET','/internal/v1/content/map-document?path=sprite-display-properties.yaml')
            current_documents_record={
                'sprite-display-properties.yaml':battlefield_property_document,
                current_relative_path:execute_content_api_request('GET','/internal/v1/content/map-document?'+urlencode({'path':current_relative_path}))}
        else:
            current_bundle_record=execute_content_api_request('GET','/internal/v1/content/review-bundle?'+urlencode({'map':current_map_identifier}))
            current_documents_record=current_bundle_record['documents']
        current_property_catalog=dict(current_documents_record['sprite-display-properties.yaml']['data'])
        for current_change_record in current_preview_changes:
            if current_property_catalog.get(current_change_record['texture'])!=current_change_record['before']:
                raise ValueError('에셋 속성이 맵 검수 중 변경되었습니다. 다시 검증하세요.')
            current_property_catalog[current_change_record['texture']]=current_change_record['after']
        current_map_data=current_documents_record[current_relative_path]['data']
        current_object_records=current_map_data.get('objects',[])
        terrain_blocked = None
        if is_battlefield_document and current_map_data.get(OBSTACLE_LAYOUT) == EXPLICIT_LAYOUT:
            # 배치 속성을 바꿔도 지형과 스폰 후보는 같으므로 두 미리보기 전에 한 번만 검사한다.
            columns, rows, terrain_blocked = explicit_grid(current_map_data)
            validate_spawns(current_map_data, columns, rows, terrain_blocked)
        if current_relative_path.startswith('field_tiles/'):
            current_elevation_rows=current_documents_record['terrain/maps/'+current_map_identifier+'.yaml']['data'][ELEVATIONS]
        else:
            current_elevation_rows = current_map_data.get(ELEVATIONS)
            if current_elevation_rows is None:
                current_elevation_rows = [[0] * current_map_data[COLUMNS] for _ in range(current_map_data[ROWS])]
        if is_battlefield_document:
            # 같은 지형을 기준으로 속성 변경 전부터 있던 경고를 구별한다.
            current_previous_warnings = battlefield_placement_warnings(
                current_object_records, battlefield_property_document['data'], current_elevation_rows,
                terrain_blocked=terrain_blocked,
            )
            for current_validation_message in battlefield_placement_warnings(
                current_object_records, current_property_catalog, current_elevation_rows,
                terrain_blocked=terrain_blocked,
            ):
                current_warning_label='변경 전과 동일한 경고' if current_validation_message in current_previous_warnings else '변경 후 경고'
                current_map_warnings.append({'map':current_map_path,'message':current_warning_label+' · '+current_validation_message})
            continue
        try:
            validate_scenery_object_collisions(current_object_records,current_property_catalog,current_elevation_rows)
        except (ValueError,KeyError,TypeError,IndexError) as current_map_error:
            current_map_warnings.append({'map':current_map_path,'message':str(current_map_error)})
    if battlefield_review_generation is not None and execute_content_api_request('GET','/internal/v1/content/status')['generation']!=battlefield_review_generation:
        raise ValueError('전장 검토 중 맵 데이터가 변경되었습니다. 다시 검토하세요.')
    return sorted(current_map_paths),current_map_warnings


def preview_database_editor_changes(current_request_payload):
    if not isinstance(current_request_payload,dict) or set(current_request_payload)!={'revision','changes'}:
        raise ValueError('revision·changes가 필요합니다.')
    current_revision_records=json.loads(current_request_payload['revision'])
    current_change_records=current_request_payload['changes']
    if not isinstance(current_change_records,list) or not 1<=len(current_change_records)<=1000:
        raise ValueError('변경할 에셋 1~1000개가 필요합니다.')
    current_preview_token=hashlib.sha256(json.dumps(current_request_payload,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    current_backend_changes=[]
    current_preview_changes=[]
    current_asset_records=[]
    current_seen_identifiers=set()
    for current_change_record in current_change_records:
        if (not isinstance(current_change_record,dict) or set(current_change_record)!={'texture','values'}
                or not isinstance(current_change_record['values'],dict) or not current_change_record['values']
                or set(current_change_record['values'])-EDITOR_MUTABLE_FIELDS):
            raise ValueError('허용되지 않은 에셋 변경 필드')
        current_asset_identifier=current_change_record['texture']
        if current_asset_identifier in current_seen_identifiers or current_asset_identifier not in current_revision_records:
            raise ValueError('에셋 ID 중복 또는 기준 revision 누락')
        current_seen_identifiers.add(current_asset_identifier)
        current_asset_record=execute_content_api_request('GET','/internal/v1/content/billboards/'+quote(current_asset_identifier,safe=''))
        if current_asset_record['revision']!=current_revision_records[current_asset_identifier]:
            raise ValueError('에셋이 변경되었습니다. 최신 값을 조회하세요: '+current_asset_identifier)
        current_asset_records.append(current_asset_record)
        current_original_values=current_asset_record['properties']
        if not isinstance(current_original_values,dict):
            raise ValueError('공용 속성이 없는 에셋은 최초 등록 절차를 확인하세요.')
        validate_placement_override(current_original_values, current_change_record['values'])
        current_updated_values=normalize_sprite_property_precision(calculate_billboard_intersection_properties(
            {**current_original_values,**current_change_record['values']}))
        if current_updated_values==current_original_values:
            raise ValueError('변경 없는 에셋은 제외하세요: '+current_asset_identifier)
        current_backend_changes.append({'assetId':current_asset_identifier,'requestId':current_preview_token+':'+current_asset_identifier,
            'expectedRevision':current_asset_record['revision'],'properties':current_updated_values})
        current_preview_changes.append({'texture':current_asset_identifier,'before':current_asset_record['properties'],'after':current_updated_values})
    current_affected_maps,current_map_warnings=inspect_database_billboard_maps(current_asset_records,current_preview_changes)
    EDITOR_STORAGE_DIRECTORY.mkdir(parents=True,exist_ok=True)
    current_pending_path=EDITOR_STORAGE_DIRECTORY/(current_preview_token+'-database.json')
    current_pending_path.write_text(json.dumps({'changes':current_backend_changes},ensure_ascii=False))
    return {'token':current_preview_token,'changes':current_preview_changes,'maps':current_affected_maps,'map_warnings':current_map_warnings,
        'note':'현행 맵의 접지·장식 충돌을 미리보기 시점에 검사합니다. 이후 맵 변경이나 전체 게임 통행 검증은 보장하지 않습니다. DB 저장 후 파일은 주기적으로 스냅샷됩니다.'}


def save_database_editor_changes(current_request_payload):
    if not isinstance(current_request_payload,dict) or set(current_request_payload)!={'revision','changes','token'}:
        raise ValueError('revision·changes·token이 필요합니다.')
    current_validation_payload={current_field_name:current_request_payload[current_field_name] for current_field_name in ('revision','changes')}
    current_preview_token=hashlib.sha256(json.dumps(current_validation_payload,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()).hexdigest()
    if current_preview_token!=current_request_payload['token']:
        raise ValueError('검증 후 입력이 변경되었습니다.')
    current_pending_path=EDITOR_STORAGE_DIRECTORY/(current_preview_token+'-database.json')
    if not current_pending_path.is_file():raise ValueError('먼저 변경 검증을 실행하세요.')
    current_backend_payload=json.loads(current_pending_path.read_text())
    return execute_content_api_request('POST','/internal/v1/content/billboard-changes',current_backend_payload)


def save_database_sprite_anchor(current_request_payload):
    """이전 앵커 저장 명령도 공용 DB 속성·revision 저장 경로를 사용한다."""
    import re
    current_required_fields={'map','kind','texture','anchorX','anchorY','expected','requestId','expectedRevision'}
    if not isinstance(current_request_payload,dict) or set(current_request_payload) not in (current_required_fields,current_required_fields|{'layout'}):
        raise ValueError('DB 앵커 저장은 맵·종류·텍스처·앵커·expected·requestId·expectedRevision이 필요합니다.')
    if (not isinstance(current_request_payload['requestId'],str) or not 1<=len(current_request_payload['requestId'])<=128
            or type(current_request_payload['expectedRevision']) is not int or current_request_payload['expectedRevision']<1):
        raise ValueError('requestId와 양의 정수 expectedRevision이 필요합니다.')
    current_texture_key=current_request_payload['texture']
    current_map_identifier=current_request_payload['map']
    if (not isinstance(current_texture_key,str) or not re.fullmatch('[a-z][a-z0-9-]*',current_texture_key)
            or not isinstance(current_map_identifier,str) or not re.fullmatch('[a-z0-9-]+',current_map_identifier)
            or current_request_payload['kind'] not in ('town','field')):
        raise ValueError('맵·종류·텍스처 ID 오류')
    current_request_digest=hashlib.sha256(json.dumps(current_request_payload,sort_keys=True,allow_nan=False).encode()).hexdigest()
    current_pending_path=EDITOR_STORAGE_DIRECTORY/(current_request_digest+'-anchor-database.json')
    if not current_pending_path.exists():
        current_asset_record=execute_content_api_request('GET','/internal/v1/content/billboards/'+quote(current_texture_key,safe=''))
        if (current_asset_record['retired'] or current_asset_record['properties']!=current_request_payload['expected']
                or current_asset_record['revision']!=current_request_payload['expectedRevision']):
            raise ValueError('공용 속성이 변경되었거나 폐기된 에셋입니다. 새로고침하세요.')
        current_map_path='assets/maps/'+('city_layouts' if current_request_payload['kind']=='town' else 'field_tiles')+'/'+current_map_identifier+'.yaml'
        if not any(current_usage_record['path']==current_map_path for current_usage_record in current_asset_record['metadata']['mapReferences']):
            raise ValueError('선택 맵에서 사용하지 않는 빌보드입니다.')
        current_layout_values=current_request_payload.get('layout',{})
        if not isinstance(current_layout_values,dict) or (current_layout_values and set(current_layout_values)!={'groundFootprintColumns','groundFootprintRows','displayHeight'}):
            raise ValueError('바닥 열·행과 표시 높이가 필요합니다.')
        current_updated_values=normalize_sprite_property_precision(calculate_billboard_intersection_properties(
            {**current_asset_record['properties'],**current_layout_values,
             'anchorX':current_request_payload['anchorX'],'anchorY':current_request_payload['anchorY']}))
        current_backend_payload={'changes':[{'assetId':current_texture_key,
            'requestId':'anchor:'+current_request_payload['requestId'],
            'expectedRevision':current_asset_record['revision'],'properties':current_updated_values}]}
        EDITOR_STORAGE_DIRECTORY.mkdir(parents=True,exist_ok=True)
        current_pending_path.write_text(json.dumps(current_backend_payload,ensure_ascii=False,allow_nan=False))
    current_save_result=execute_content_api_request('POST','/internal/v1/content/billboard-changes',json.loads(current_pending_path.read_text()))
    return {**current_save_result,'map':current_map_identifier,'scope':'asset','texture':current_texture_key}
