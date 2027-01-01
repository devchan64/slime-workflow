"""공용 빌보드 목록·일괄 속성 검증·저장. 기존 이미지 변경 잠금을 공유한다."""
from workflow.domains.map_assets.source_contract import SPRITE_PROPERTIES_PATH
from slime_engine.city import city_elevations
from slime_engine.geometry import COLUMNS, ROWS
from slime_engine.terrain import ELEVATIONS, HEIGHT_MOVEMENT, MOVEMENT_VERSION, elevation_grid
from slime_engine.battlefield import EXPLICIT_LAYOUT, OBSTACLE_LAYOUT
from slime_engine.billboard import (
    ANCHOR_MODE, ANCHOR_X, ANCHOR_Y, CONTACT_MODES, INTERSECTION, MOVEMENT_FIELDS, PLACEMENT_ANCHOR,
)
from workflow.common.asset_registrations import registration_edit, RegistrationEdit, RegistrationPending, commit_registration, physical_files
from workflow.common.map_asset_sources import checked_field_elevations
from workflow.common.map_consumer_lock import resolve_map_consumer_lock
from workflow.maintenance.sync_billboard_catalog import load_billboard_catalog, list_billboard_catalog_paths, write_billboard_catalog, prepare_billboard_catalog_files
from workflow.common.sprite_display_properties import normalize_sprite_property_precision
import hashlib
from workflow.domains.map_assets.display_lock import prepare_display_lock
import json
import os
from datetime import datetime, timezone
from pathlib import Path
import yaml
from workflow.common.sprite_display_properties import SHADOW_SHAPE_FIELD, validate_sprite_display_properties, calculate_billboard_blocking_state, calculate_billboard_intersection_properties
from workflow.maintenance.sync_billboard_catalog import build_catalog_reference, load_unique_yaml_document

FIELD_TILE_DIRECTORY = 'field_tiles'
CITY_LAYOUT_DIRECTORY = 'city_layouts'
FIELD_TERRAIN_DIRECTORY = 'terrain/maps'
MAP_ROOT = 'assets/maps'
EDITOR_GRADIENT_FIELDS = {'shadowGradientStart','shadowLengthRatio','shadowOpacity'}
EDITOR_REQUIRED_FIELDS = {
    *MOVEMENT_FIELDS, ANCHOR_X, ANCHOR_Y, 'displayHeight',
    'shadowOffsetColumn', 'shadowOffsetRow', 'shadowScaleX', 'shadowScaleY',
}
EDITOR_OPTIONAL_SHADOW_FIELDS = EDITOR_GRADIENT_FIELDS | {SHADOW_SHAPE_FIELD}
EDITOR_MUTABLE_FIELDS = EDITOR_REQUIRED_FIELDS | EDITOR_OPTIONAL_SHADOW_FIELDS | {PLACEMENT_ANCHOR}
EDITOR_STORAGE_DIRECTORY = Path(__file__).resolve().parents[3]/'.tmp/map-asset-editor'


def preview_elevations(data: dict, *, legacy_flat: bool = False) -> list[list[int]]:
    """이전 미리보기 응답에 크기가 없으면 고도표에서만 추론한다. 선언한 크기는 우선한다."""
    heights = data.get(ELEVATIONS)
    source = {} if legacy_flat and heights is None else data
    columns, rows = data.get(COLUMNS), data.get(ROWS)
    if isinstance(heights, list) and heights and isinstance(heights[0], (list, str)):
        columns = data.get(COLUMNS, len(heights[0]))
        rows = data.get(ROWS, len(heights))
    return elevation_grid(source, columns, rows)


def preview_field_elevations(data: dict) -> list[list[int]]:
    """야외 원본만 이동 버전별로 검사한다. 이전 응답은 크기가 생략될 수 있다."""
    if data.get(MOVEMENT_VERSION) == HEIGHT_MOVEMENT:
        return checked_field_elevations(data)
    return preview_elevations(data)


def read_editor_snapshot(current_asset_root=None,current_category_name=None):
    if current_asset_root is None:
        from workflow.common.map_tile_assets import load_registered_tiles
        current_asset_root = load_registered_tiles()[0]
    current_asset_root = Path(current_asset_root)
    current_source_paths = [current_asset_root/SPRITE_PROPERTIES_PATH,RegistrationEdit.open(current_asset_root),current_asset_root/'assets/billboards/catalog.yaml',resolve_map_consumer_lock(current_asset_root)]
    current_source_paths.extend(list_billboard_catalog_paths(current_asset_root)[1:])
    current_source_bytes = {current_source_path:current_source_path.read_bytes() for current_source_path in current_source_paths}
    current_revision_hash = hashlib.sha256(b''.join(hashlib.sha256(current_content_bytes).digest() for current_content_bytes in current_source_bytes.values())).hexdigest()
    current_property_document = load_unique_yaml_document(current_source_paths[0])
    validate_sprite_display_properties(current_property_document['data'])
    current_catalog_document = load_billboard_catalog(current_asset_root,current_category_name)
    return current_asset_root,current_source_paths,current_source_bytes,current_revision_hash,current_property_document,current_catalog_document


def load_editor_catalog(current_request_payload, current_asset_root=None):
    if not isinstance(current_request_payload,dict) or set(current_request_payload)-{'category'}:raise ValueError('목록 조회에는 category만 지정하세요.')
    current_category_name=current_request_payload.get('category')
    current_asset_root,current_source_paths,current_source_bytes,current_revision_hash,current_property_document,current_catalog_document=read_editor_snapshot(current_asset_root,current_category_name)
    current_asset_rows=[]
    for current_asset_record in current_catalog_document['billboards']:
        current_texture_key=current_asset_record['texture_key'];current_family_record=current_catalog_document['families'][current_asset_record['family']]
        current_asset_rows.append({'texture':current_texture_key,'name':current_family_record['name'],'category':current_family_record['review_category'],'image':str(current_asset_root/current_asset_record['source_file']['path']),'size':[current_asset_record['source_file']['width'],current_asset_record['source_file']['height']],'properties':current_property_document['data'].get(current_texture_key),'maps':current_asset_record['map_references'],'modeling':current_asset_record['modeling'],'metadata':current_asset_record.get('metadata_references',[])})
    return {'revision':current_revision_hash,'assets':current_asset_rows}


def validate_placement_override(original: dict, changes: dict) -> None:
    """수동 앵커의 표시 방향은 조회할 때 정하므로 편집 값으로 저장할 수 없다."""
    if original.get(ANCHOR_MODE) in CONTACT_MODES and PLACEMENT_ANCHOR in changes:
        raise ValueError('상하 배치는 앵커에서 자동 판정됩니다.')


def normalize_billboard_edit(original, edits):
    """부분 편집에서 요청 외 필드가 바뀌면 저장용 미리보기를 만들지 않는다."""
    merged = {**original, **edits}
    updated = normalize_sprite_property_precision(
        calculate_billboard_intersection_properties(merged), edited_fields=edits)
    if any(original.get(key) != updated.get(key) for key in (original.keys() | updated.keys()) - edits.keys()):
        raise ValueError('요청하지 않은 빌보드 속성이 변경되었습니다.')
    return updated


def prepare_editor_changes(current_request_payload,current_asset_root=None):
    if not isinstance(current_request_payload,dict) or set(current_request_payload)!={'revision','changes'}:raise ValueError('revision·changes가 필요합니다.')
    current_snapshot_values=read_editor_snapshot(current_asset_root)
    current_asset_root,current_source_paths,current_source_bytes,current_revision_hash,current_property_document,current_catalog_document=current_snapshot_values
    if current_request_payload['revision']!=current_revision_hash:raise ValueError('원본이 변경되었습니다. 목록을 새로고침한 뒤 다시 검증하세요.')
    current_change_records=current_request_payload['changes']
    if not isinstance(current_change_records,list) or not 1<=len(current_change_records)<=1000:raise ValueError('변경할 에셋 1~1000개가 필요합니다.')
    current_allowed_textures={current_record['texture_key'] for current_record in current_catalog_document['billboards']}
    current_changed_textures=set();current_diff_records=[]
    for current_change_record in current_change_records:
        if not isinstance(current_change_record,dict) or set(current_change_record)!={'texture','values'}:raise ValueError('변경 항목은 texture·values만 허용합니다.')
        current_texture_key=current_change_record['texture'];current_input_values=current_change_record['values']
        if not isinstance(current_texture_key,str) or current_texture_key not in current_allowed_textures or current_texture_key in current_changed_textures:raise ValueError('미등록 또는 중복 에셋 ID')
        if not isinstance(current_input_values,dict) or not current_input_values or set(current_input_values)-EDITOR_MUTABLE_FIELDS:raise ValueError('수정할 속성 필드 오류')
        current_original_values=current_property_document['data'].get(current_texture_key)
        if current_original_values is None:
            if set(current_input_values) - EDITOR_OPTIONAL_SHADOW_FIELDS != EDITOR_REQUIRED_FIELDS:
                raise ValueError('최초 등록에는 앵커·점유·높이·그림자·통행 속성을 모두 지정하세요.')
            current_original_values={ANCHOR_MODE: INTERSECTION,'shadowCoordinateVersion':2,'shadowSizeVersion':2}
        validate_placement_override(current_original_values, current_input_values)
        current_updated_values={**current_original_values,**current_input_values}
        validate_sprite_display_properties({current_texture_key:current_updated_values})
        current_updated_values=normalize_billboard_edit(current_original_values, current_input_values)
        validate_sprite_display_properties({current_texture_key:current_updated_values})
        if current_updated_values==current_original_values:raise ValueError('변경 없는 에셋은 제외하세요: '+current_texture_key)
        current_property_document['data'][current_texture_key]=current_updated_values;current_changed_textures.add(current_texture_key)
        current_diff_records.append({'texture':current_texture_key,'before':current_original_values,'after':current_updated_values})
    # 실제 사용 맵의 선언 접지·고도를 재검수한다. 이미지 실루엣을 접지로 오인하지 않는다.
    from workflow.domains.map_assets.placement import validate_scenery_object_collisions
    current_affected_maps=[];current_map_warnings=[]
    for current_map_path in sorted((current_asset_root/MAP_ROOT).rglob('*.yaml')):
        if current_map_path==current_source_paths[0]:continue
        current_map_document=load_unique_yaml_document(current_map_path)
        if not isinstance(current_map_document,dict):continue
        current_map_values=current_map_document.get('data',{})
        if not isinstance(current_map_values,dict):continue
        current_map_objects=current_map_values.get('objects',[])
        if not any(current_object_record.get('textureKey') in current_changed_textures for current_object_record in current_map_objects):continue
        current_relative_path=str(current_map_path.relative_to(current_asset_root))
        current_affected_maps.append(current_relative_path)
        try:
            directory = current_map_path.parent.name
            source = current_map_values
            if directory == FIELD_TILE_DIRECTORY and source.get(ELEVATIONS) is None:
                surface_path = current_asset_root / MAP_ROOT / FIELD_TERRAIN_DIRECTORY / current_map_path.name
                source = load_unique_yaml_document(surface_path)['data']
            is_city = directory == CITY_LAYOUT_DIRECTORY
            if ELEVATIONS not in source and not is_city and source.get(OBSTACLE_LAYOUT) != EXPLICIT_LAYOUT:
                raise ValueError('사용 맵의 고도 데이터가 없습니다: ' + str(current_map_path))
            if directory == FIELD_TILE_DIRECTORY:
                current_elevation_rows = preview_field_elevations(source)
            elif is_city:
                current_elevation_rows = city_elevations(source)
            else:
                current_elevation_rows = preview_elevations(source)
            validate_scenery_object_collisions(current_map_objects,current_property_document['data'],current_elevation_rows)
        except (ValueError,KeyError,FileNotFoundError,TypeError,IndexError) as current_map_error:
            current_map_warnings.append({'map':current_relative_path,'message':str(current_map_error)})
    return current_snapshot_values,{'changes':current_diff_records,'maps':current_affected_maps,'map_warnings':current_map_warnings,'note':'맵 배치·고도 문제는 경고이며 에셋 저장을 차단하지 않습니다. 맵 배치는 별도로 수정하세요.'}


def preview_editor_changes(current_request_payload,current_asset_root=None):
    current_snapshot_values,current_preview_result=prepare_editor_changes(current_request_payload,current_asset_root)
    current_preview_token=hashlib.sha256(json.dumps(current_request_payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    EDITOR_STORAGE_DIRECTORY.mkdir(parents=True,exist_ok=True)
    (EDITOR_STORAGE_DIRECTORY/(current_preview_token+'.json')).write_text(json.dumps(current_request_payload,ensure_ascii=False))
    return {**current_preview_result,'token':current_preview_token}



def hash_billboard_review_result(current_preview_record):
    """사용자가 확인한 변경 비교와 맵 경고의 공통 해시."""
    current_review_record={current_field_name:current_preview_record[current_field_name] for current_field_name in ('changes','maps','map_warnings','note')}
    current_review_bytes=json.dumps(current_review_record,sort_keys=True,ensure_ascii=False,allow_nan=False).encode()
    return hashlib.sha256(current_review_bytes).hexdigest()


def save_reviewed_billboard_changes(current_request_payload,current_preview_handler,current_save_handler):
    """호출자가 공용 편집 잠금을 보유한 상태에서 검수 비교와 저장을 수행한다."""
    if not isinstance(current_request_payload,dict) or set(current_request_payload)!={'revision','changes','token','review_sha256'}:
        raise ValueError('검수한 revision·changes·token·review_sha256이 필요합니다.')
    current_draft_record={current_field_name:current_request_payload[current_field_name] for current_field_name in ('revision','changes')}
    current_preview_record=current_preview_handler(current_draft_record)
    if current_preview_record.get('token')!=current_request_payload['token'] or hash_billboard_review_result(current_preview_record)!=current_request_payload['review_sha256']:
        raise ValueError('맵 경고 또는 검수 결과가 변경되었습니다. 다시 확인하세요.')
    return current_save_handler({**current_draft_record,'token':current_request_payload['token']})


def save_editor_changes(current_request_payload,current_asset_root=None):
    with registration_edit(current_asset_root):
        return _save_editor_changes(current_request_payload, current_asset_root)


def _save_editor_changes(current_request_payload,current_asset_root=None):
    if not isinstance(current_request_payload,dict) or set(current_request_payload)!={'token','revision','changes'}:raise ValueError('검증 token·revision·changes가 필요합니다.')
    current_validation_payload={current_field_name:current_request_payload[current_field_name] for current_field_name in ('revision','changes')}
    current_preview_token=hashlib.sha256(json.dumps(current_validation_payload,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    if current_request_payload['token']!=current_preview_token:raise ValueError('검증 이후 입력값이 변경되었습니다. 다시 검증하세요.')
    current_receipt_path=EDITOR_STORAGE_DIRECTORY/(current_preview_token+'-saved.json')
    if current_receipt_path.is_file():return json.loads(current_receipt_path.read_text())
    current_preview_path=EDITOR_STORAGE_DIRECTORY/(current_preview_token+'.json')
    if not current_preview_path.is_file() or json.loads(current_preview_path.read_text())!=current_validation_payload:raise ValueError('먼저 변경 검증을 실행하세요.')
    current_snapshot_values,current_preview_result=prepare_editor_changes(current_validation_payload,current_asset_root)
    current_asset_root,current_source_paths,current_source_bytes,current_revision_hash,current_property_document,current_catalog_document=current_snapshot_values
    current_property_bytes=yaml.safe_dump(current_property_document,allow_unicode=True,sort_keys=False).encode()
    current_old_hash=hashlib.sha256(current_source_bytes[current_source_paths[0]]).hexdigest();current_new_hash=hashlib.sha256(current_property_bytes).hexdigest()
    current_pending_files={current_source_paths[0]:current_property_bytes}
    for current_metadata_path in (current_source_paths[1],current_source_paths[3]):
        current_metadata_text=current_source_bytes[current_metadata_path].decode()
        from workflow.domains.map_assets.map_editor import update_registered_map_hashes
        current_property_relative=current_source_paths[0].relative_to(current_asset_root).as_posix()
        current_pending_files[current_metadata_path]=update_registered_map_hashes(current_metadata_text,{current_property_relative:(current_old_hash,current_new_hash)}).encode()
    current_frontend_lock = prepare_display_lock(current_asset_root, current_source_bytes, current_pending_files)
    if current_frontend_lock is not None:
        current_source_paths.append(current_frontend_lock)
    current_backup_directory=EDITOR_STORAGE_DIRECTORY/(current_preview_token+'-backup');current_backup_directory.mkdir(exist_ok=True)
    for current_file_index,(current_file_path,current_file_bytes) in enumerate(physical_files(current_source_bytes).items()):(current_backup_directory/str(current_file_index)).write_bytes(current_file_bytes)
    (current_backup_directory/'paths.json').write_text(json.dumps([str(current_file_path) for current_file_path in physical_files(current_source_bytes)]))
    for current_file_path,current_file_bytes in current_source_bytes.items():
        if current_file_path.read_bytes()!=current_file_bytes:raise ValueError('저장 직전에 원본이 변경되었습니다. 다시 검증하세요.')
    try:
        for current_file_path,current_file_bytes in physical_files(current_pending_files).items():
            current_temporary_path=current_file_path.with_name(current_file_path.name+'.editor-tmp');current_temporary_path.write_bytes(current_file_bytes);os.replace(current_temporary_path,current_file_path)
        current_synced_catalog=build_catalog_reference(current_asset_root)
        write_billboard_catalog(current_asset_root,current_synced_catalog)
        current_result_record={'saved':True,'count':len(current_preview_result['changes']),'maps':current_preview_result['maps'],'map_warnings':current_preview_result['map_warnings'],'saved_at':datetime.now(timezone.utc).isoformat(),'sha256':current_new_hash}
        commit_registration(current_pending_files)
    except RegistrationPending:
        raise
    except Exception:
        for current_file_path,current_file_bytes in physical_files(current_source_bytes).items():current_file_path.write_bytes(current_file_bytes)
        raise
    current_receipt_path.write_text(json.dumps(current_result_record,ensure_ascii=False))
    return current_result_record
