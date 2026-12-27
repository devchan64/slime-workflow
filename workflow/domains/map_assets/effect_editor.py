"""이펙트 좌표 검수의 공용 DB 명령. 이미지는 기존 등록 원본을 조회한다."""
from workflow.domains.map_assets.effect_contract import (
    ANIMATION_DATA_FIELD,
    ANIMATION_FIELD,
    BILLBOARD_GLOW_RENDERER,
    BILLBOARD_PATH_PREFIX,
    EFFECTS_PATH,
    EFFECT_ASSET_DIRECTORY,
    EFFECT_ID,
    EFFECT_LIST_COMMAND,
    EFFECT_LOAD_COMMAND,
    EFFECT_PATH_PREFIX,
    EFFECT_REGISTER_COMMAND,
    EFFECT_REPLACE_COMMAND,
    EFFECT_SAVE_COMMAND,
    FOG_RENDERER,
    EFFECT_SOURCE_FIELDS,
    IMAGE_FIELD,
    REPLACE_SUFFIX,
    REVIEWED_EFFECTS_PATH,
    SWARM_RENDERER,
    WAYPOINT_ANIMATION_RENDERER,
)
from workflow.domains.map_assets.database_contract import CONTENT_STATUS_PATH
from workflow.common.content_storage import DATABASE_STORAGE_MODE
import base64
import hashlib
import json
from pathlib import Path

import yaml
from urllib.parse import quote
from workflow.domains.map_assets.database_client import execute_content_api_request
from workflow.common.actor_ledger import read_asset_bytes
from workflow.common.map_tile_assets import load_registered_tiles, resolve_registered_asset


def validate_effect_registration_conflicts(current_effect_value):
    """현재 콘텐츠 DB에서 신규 ID와 정렬 연결의 충돌을 확인한다."""
    if not isinstance(current_effect_value,dict) or not isinstance(current_effect_value.get(EFFECT_ID),str):
        raise ValueError('신규 이펙트 ID 오류')
    current_required_capability={BILLBOARD_GLOW_RENDERER:'reviewedBillboardEffectRegistration',SWARM_RENDERER:'effectAlignmentUniqueness',FOG_RENDERER:'effectAlignmentUniqueness'}.get(current_effect_value.get('renderer'))
    if current_required_capability:
        current_status_record=execute_content_api_request('GET',CONTENT_STATUS_PATH)
        if (
            not isinstance(current_status_record, dict)
            or not isinstance(current_status_record.get('capabilities'), dict)
            or current_status_record['capabilities'].get(current_required_capability) is not True
        ):
            raise ValueError('콘텐츠 서비스가 요청한 이펙트 등록 또는 교체를 지원하지 않습니다. 에셋 서비스를 업데이트한 뒤 다시 검토하세요.')
    current_alignment_value=current_effect_value.get('alignment')
    current_texture_value=current_alignment_value.get('texture') if isinstance(current_alignment_value,dict) else None
    current_key_value=current_alignment_value.get('key') if isinstance(current_alignment_value,dict) else None
    current_effect_list=execute_content_api_request('GET',EFFECTS_PATH)
    if not isinstance(current_effect_list,dict) or not isinstance(current_effect_list.get('effects'),list):
        raise ValueError('콘텐츠 DB 이펙트 목록 오류')
    for current_existing_effect in current_effect_list['effects']:
        if not isinstance(current_existing_effect,dict):
            raise ValueError('콘텐츠 DB 이펙트 항목 오류')
        current_existing_alignment=current_existing_effect.get('alignment')
        if (
            current_existing_effect.get(EFFECT_ID) == current_effect_value.get(EFFECT_ID)
            or (isinstance(current_alignment_value, dict) and isinstance(current_existing_alignment, dict) and (current_existing_alignment.get('texture') == current_texture_value or current_existing_alignment.get('key') == current_key_value))
        ):
            raise ValueError('동일 ID 또는 정렬 텍스처·키를 사용하는 이펙트가 이미 있습니다.')
    return {'available':True}


def register_reviewed_effect_with_target(current_request_payload):
    """공용 편집 잠금 안에서 이펙트 충돌과 대상 리비전을 확인한다."""
    import re
    from workflow.domains.map_assets.database_editor import load_database_editor_catalog
    if not isinstance(current_request_payload,dict) or set(current_request_payload)!={'effect','target_revision'}:
        raise ValueError('이펙트와 검토한 대상 리비전이 필요합니다.')
    current_effect_value=current_request_payload['effect']
    if not isinstance(current_effect_value,dict) or not isinstance(current_effect_value.get('alignment'),dict):
        raise ValueError('정렬 정보가 있는 이펙트만 지원합니다.')
    current_alignment_value=current_effect_value['alignment']
    current_texture_value=current_alignment_value.get('texture')
    current_key_value=current_alignment_value.get('key')
    if any(not isinstance(value,str) or not re.fullmatch(r'[a-z][a-z0-9-]{0,95}',value) for value in (current_texture_value,current_key_value)):
        raise ValueError('이펙트 연결 식별자 오류')
    validate_effect_registration_conflicts(current_effect_value)
    if current_effect_value.get('renderer')==BILLBOARD_GLOW_RENDERER:
        if type(current_request_payload['target_revision']) is not int or current_request_payload['target_revision'] < 1:
            raise ValueError('빌보드 대상 리비전 오류')
        current_catalog_value=load_database_editor_catalog({})
        if not isinstance(current_catalog_value,dict) or not isinstance(current_catalog_value.get('assets'),list):
            raise ValueError('빌보드 DB 목록 오류')
        current_matches=[item for item in current_catalog_value['assets'] if isinstance(item,dict) and item.get('texture')==current_texture_value]
        if (
            current_catalog_value.get('storage') != DATABASE_STORAGE_MODE
            or len(current_matches) != 1
            or current_matches[0].get('databaseRevision') != current_request_payload['target_revision']
        ):
            raise ValueError('빌보드 대상이 변경되었습니다. 다시 검토하세요.')
        current_asset_root,current_asset_records=load_registered_tiles()
        for current_path_field in EFFECT_SOURCE_FIELDS:
            if current_path_field==IMAGE_FIELD or current_path_field in current_effect_value:
                resolve_registered_asset(current_effect_value.get(current_path_field),current_asset_root,current_asset_records,EFFECT_ASSET_DIRECTORY)
        return execute_content_api_request('POST',REVIEWED_EFFECTS_PATH,{'effect':current_effect_value,'expectedBillboardRevision':current_request_payload['target_revision']})
    elif current_request_payload['target_revision'] is not None:
        raise ValueError('빌보드 발광이 아닌 이펙트에 대상 리비전을 사용할 수 없습니다.')
    return execute_effect_editor_command(EFFECT_REGISTER_COMMAND,current_effect_value)


def waypoint_payload(effect, path, provenance):
    """스냅샷에는 등록 경로만 보내고 원장에는 해시를 확인한 애니메이션 본문도 보낸다."""
    status = execute_content_api_request('GET', CONTENT_STATUS_PATH)
    if 'latestSnapshot' in status and 'tableLedger' not in status:
        return {key: value for key, value in effect.items() if key != ANIMATION_DATA_FIELD}
    metadata = json.loads(read_asset_bytes(path, provenance['sha256']))
    return {**effect, ANIMATION_DATA_FIELD: metadata}


def is_reviewable_effect(effect):
    return 'alignment' in effect or effect.get('renderer') == WAYPOINT_ANIMATION_RENDERER


def submit_effect_update(method, payload, suffix=''):
    # 수정 대상 ID는 URL에만 넣고 요청 본문에서는 제외한다.
    path = EFFECT_PATH_PREFIX + quote(payload[EFFECT_ID], safe='') + suffix
    body = {key: value for key, value in payload.items() if key != EFFECT_ID}
    return execute_content_api_request(method, path, body)


def execute_effect_editor_command(current_command_name,current_request_payload):
    if current_command_name == EFFECT_REPLACE_COMMAND:
        if not isinstance(current_request_payload,dict) or set(current_request_payload)!={EFFECT_ID,'expectedRevision','requestId','effect'}:raise ValueError('기존 ID·리비전·요청 ID·새 이펙트가 필요합니다.')
        current_asset_root,current_asset_records=load_registered_tiles()
        current_new_effect=current_request_payload['effect']
        if not isinstance(current_new_effect,dict):raise ValueError('새 이펙트 형식 오류')
        for current_path_field in EFFECT_SOURCE_FIELDS:
            source_path, provenance = resolve_registered_asset(current_new_effect.get(current_path_field),current_asset_root,current_asset_records,EFFECT_ASSET_DIRECTORY)
            if current_path_field == ANIMATION_FIELD:
                current_new_effect = waypoint_payload(current_new_effect, source_path, provenance)
        current_request_payload = dict(current_request_payload, effect=current_new_effect)
        return submit_effect_update('POST', current_request_payload, REPLACE_SUFFIX)
    if current_command_name == EFFECT_REGISTER_COMMAND:
        if not isinstance(current_request_payload,dict):
            raise ValueError('이펙트 등록 입력은 객체여야 합니다.')
        validate_effect_registration_conflicts(current_request_payload)
        current_asset_root,current_asset_records=load_registered_tiles()
        for current_path_field in EFFECT_SOURCE_FIELDS:
            if current_path_field==IMAGE_FIELD or current_path_field in current_request_payload:
                source = resolve_registered_asset(current_request_payload.get(current_path_field),current_asset_root,current_asset_records,EFFECT_ASSET_DIRECTORY)
                if current_path_field == ANIMATION_FIELD and current_request_payload.get('renderer') == WAYPOINT_ANIMATION_RENDERER:
                    current_request_payload = waypoint_payload(current_request_payload, *source)
        return execute_content_api_request('POST',EFFECTS_PATH,current_request_payload)
    if current_command_name == EFFECT_SAVE_COMMAND:
        if set(current_request_payload) not in ({EFFECT_ID,'expectedRevision','requestId','alignment'},{EFFECT_ID,'expectedRevision','requestId','alignment',IMAGE_FIELD}):
            raise ValueError('이펙트 저장 필드 오류')
        if IMAGE_FIELD in current_request_payload:
            current_asset_root,current_asset_records=load_registered_tiles()
            resolve_registered_asset(current_request_payload[IMAGE_FIELD],current_asset_root,current_asset_records,EFFECT_ASSET_DIRECTORY)
        return submit_effect_update('PATCH', current_request_payload)
    current_effect_records=execute_content_api_request('GET',EFFECTS_PATH)['effects']
    if current_command_name == EFFECT_LIST_COMMAND:
        if current_request_payload!={}:raise ValueError('목록 조회는 빈 입력을 사용합니다.')
        return {'effects': [
            {EFFECT_ID: effect[EFFECT_ID], 'name': effect['name']}
            for effect in current_effect_records if is_reviewable_effect(effect)
        ]}
    if current_command_name != EFFECT_LOAD_COMMAND or set(current_request_payload)!={EFFECT_ID}:raise ValueError('지원하지 않는 이펙트 명령·입력')
    current_effect_record=next((current_record for current_record in current_effect_records if current_record[EFFECT_ID]==current_request_payload[EFFECT_ID]),None)
    if not current_effect_record or not is_reviewable_effect(current_effect_record):
        raise ValueError('검수용 이펙트를 선택하세요.')
    current_asset_root,current_asset_records=load_registered_tiles()
    current_image_path,_=resolve_registered_asset(current_effect_record[IMAGE_FIELD],current_asset_root,current_asset_records,EFFECT_ASSET_DIRECTORY)
    current_billboard_bytes=None
    if current_effect_record['renderer'] not in (SWARM_RENDERER,FOG_RENDERER,WAYPOINT_ANIMATION_RENDERER):
        current_billboard_record=execute_content_api_request('GET',BILLBOARD_PATH_PREFIX+quote(current_effect_record['alignment']['texture'],safe=''))
        current_billboard_path=(current_asset_root/current_billboard_record['image']['path']).resolve()
        if not current_billboard_path.is_relative_to(current_asset_root/'assets/billboards'):raise ValueError('빌보드 경로 이탈')
        current_billboard_bytes=current_billboard_path.read_bytes()
        if hashlib.sha256(current_billboard_bytes).hexdigest()!=current_billboard_record['image']['sha256']:raise ValueError('빌보드 이미지 해시 불일치')
    current_animation_metadata=None
    if current_effect_record['renderer']==WAYPOINT_ANIMATION_RENDERER:
        path, provenance = resolve_registered_asset(current_effect_record[ANIMATION_FIELD],current_asset_root,current_asset_records,EFFECT_ASSET_DIRECTORY)
        current_animation_metadata = current_effect_record.get(ANIMATION_DATA_FIELD)
        if current_animation_metadata is None:
            current_animation_metadata = json.loads(read_asset_bytes(path, provenance['sha256']))
        if len(current_animation_metadata.get('frames',[])) != current_effect_record['frames']:
            raise ValueError('웨이포인트 애니메이션 프레임 수 오류')
    manifest_path=Path(__file__).resolve().parents[3]/'gui/ui/map/vendor/field-renderer/manifest.yaml'
    version=yaml.safe_load(manifest_path.read_text())['version']
    return {'rendererModule':f'/isloon-map-review/vendor/field-renderer/{version}/field-renderer.mjs','animationMetadata':current_animation_metadata,'document':current_effect_record,'revision':hashlib.sha256(json.dumps(current_effect_record,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest(),
        'sheetImage':'data:image/png;base64,'+base64.b64encode(current_image_path.read_bytes()).decode(),
        'hostImage':('data:image/png;base64,'+base64.b64encode(current_billboard_bytes).decode()) if current_billboard_bytes is not None else None}
