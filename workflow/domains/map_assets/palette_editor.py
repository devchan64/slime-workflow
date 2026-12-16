"""팔레트 버전을 등록하고 선택한 맵 한 개의 외형만 교체한다."""
from copy import deepcopy
from hashlib import sha256
from pathlib import PurePosixPath
from time import monotonic, sleep
from urllib.parse import urlencode

from workflow.common.map_ledger import canonical_map_bytes, read_map_ledger
from workflow.domains.map_assets.database_client import execute_content_api_request
from workflow.domains.map_assets.database_snapshot import execute_content_snapshot_cycle
from workflow.domains.map_assets.map_ledger_save import configured_map_repository, read_map_publication, save_published_map_changes

PALETTE_SERVICE_ROUTE = '/internal/v1/content/map-palettes'


def project_palette_change(current_edit_record, current_source_document, current_alias_name, current_target_palette, replacement=None):
    """원장의 실행 문서에서 선택한 별칭에 해당하는 텍스처만 바꾼다. DB가 전체 복원 결과를 재검증한다."""
    current_document_value = deepcopy(current_source_document)
    current_change_list = []
    current_entry_catalog = current_target_palette['entries']

    if replacement is not None and (
            not isinstance(replacement, dict) or set(replacement) != {'reference', 'index', 'entry'}
            or type(replacement['index']) is not int or replacement['index'] < 0
            or not isinstance(replacement['entry'], str) or not isinstance(replacement['reference'], str)
            or replacement['reference'] == current_alias_name + '.' + replacement['entry']):
        raise ValueError('교체할 배치와 다른 항목을 선택하세요.')
    matched = 0
    consumed = 0

    def update_texture_slot(current_edit_slot, current_runtime_slot, current_reference_name, current_texture_name):
        nonlocal matched, consumed
        current_reference_value = current_edit_slot.get(current_reference_name, '')
        if not current_reference_value.startswith(current_alias_name + '.'):
            return
        current_entry_name = current_reference_value.split('.', 1)[1]
        if replacement and current_reference_value == replacement['reference']:
            if matched == replacement['index']:
                entry = current_entry_catalog.get(replacement['entry'], {})
                previous = current_entry_catalog.get(current_entry_name, {})
                if not entry.get('textureKey') or entry.get('layer') != previous.get('layer'):
                    raise ValueError('같은 레이어의 외형 항목을 선택하세요.')
                current_entry_name = replacement['entry']
                current_edit_slot[current_reference_name] = current_alias_name + '.' + current_entry_name
                consumed += 1
            matched += 1
        current_target_key = current_entry_catalog.get(current_entry_name, {}).get('textureKey')
        if not current_target_key:
            raise ValueError('새 팔레트에 외형 항목이 없습니다. ' + current_entry_name)
        if current_runtime_slot[current_texture_name] != current_target_key:
            current_change_list.append(dict(entry=current_entry_name, position=current_runtime_slot.get('position'),
                id=current_runtime_slot.get('id'), before=current_runtime_slot[current_texture_name], after=current_target_key))
            current_runtime_slot[current_texture_name] = current_target_key

    current_edit_data = current_edit_record['document']['data']
    current_runtime_data = current_document_value['data']
    update_texture_slot(current_edit_data, current_runtime_data, 'cliffEntryRef', 'cliffTextureKey')
    for current_collection_name in ('objects', 'groundOverrides', 'groundDecals', 'cliffOverrides'):
        for current_edit_slot, current_runtime_slot in zip(current_edit_data.get(current_collection_name, []),
                current_runtime_data.get(current_collection_name, []), strict=True):
            update_texture_slot(current_edit_slot, current_runtime_slot, 'entryRef', 'textureKey')
    if replacement and consumed != 1:
        raise ValueError('교체할 배치 위치를 다시 선택하세요.')
    return current_document_value, current_change_list


def validate_palette_placement(root, documents, path, candidate):
    """외형만 바꿀 때도 지도 편집기의 점유 및 이동 검사를 적용한다."""
    from workflow.common.sprite_display_properties import (
        apply_sprite_display_properties, collect_billboard_blocked_cells, validate_sprite_display_properties)
    from workflow.domains.map_assets.city_layout_validation import validate_content_city_document
    from workflow.domains.map_assets.placement import validate_scenery_object_collisions

    if path.startswith('terrain/battlefields/'):
        return  # 저장 시 게임 서버가 명시적 차단 칸과 점유 범위를 검증한다.
    from workflow.maintenance.sync_billboard_catalog import load_unique_yaml_document
    properties = validate_sprite_display_properties(load_unique_yaml_document(root / 'assets/maps/sprite-display-properties.yaml')['data'])
    if path.startswith('city_layouts/'):
        validate_content_city_document(properties, candidate)
    elif path.startswith('field_tiles/'):
        terrain = documents[path.replace('field_tiles/', 'terrain/maps/', 1)]['data']
        validate_scenery_object_collisions(candidate['data'].get('objects', []), properties, terrain['elevations'])
    else:
        raise ValueError('팔레트를 적용할 수 없는 맵입니다.')

    def blocked_cells(document):
        data = deepcopy(document['data'])
        apply_sprite_display_properties(data, properties)
        return collect_billboard_blocked_cells(data.get('objects', []))

    if blocked_cells(documents[path]) != blocked_cells(candidate):
        raise ValueError('외형 교체로 이동 차단 칸이 달라집니다. 지도 편집에서 배치를 조정하세요.')


def execute_palette_editor_command(current_request_payload):
    current_asset_root = configured_map_repository()
    if current_asset_root is None:
        raise ValueError('팔레트 편집에는 에셋 DB와 맵 원장 연결이 필요합니다.')
    current_action_name = current_request_payload.get('action')
    if current_action_name == 'list':
        return execute_content_api_request('GET', PALETTE_SERVICE_ROUTE)
    if current_action_name == 'register':
        current_result_record = execute_content_api_request('POST', PALETTE_SERVICE_ROUTE,
            dict(expectedGeneration=current_request_payload['generation'], palette=current_request_payload['palette']))
        current_generation_number = current_result_record['generation']
        current_deadline_time = monotonic() + 30
        while not read_map_publication(current_generation_number):
            if monotonic() >= current_deadline_time:
                raise RuntimeError('버전 등록 후 원장 발행 대기 시간 초과. DB 동기화 상태를 확인하세요.')
            sleep(0.25)
        current_sync_result = execute_content_snapshot_cycle(None, expected_map_generation=current_generation_number,
                                                             expected_map_sources={})
        if not current_sync_result.get('ledgerSynced') or current_sync_result.get('generation') != current_generation_number:
            raise RuntimeError('등록된 팔레트의 원장 동기화를 확인하세요.')
        return current_result_record
    if current_action_name not in ('positions', 'usage', 'preview', 'apply'):
        raise ValueError('지원하지 않는 팔레트 명령입니다.')
    current_source_binding = dict(id=current_request_payload['id'], version=current_request_payload['version'])
    current_catalog_record = execute_content_api_request('GET', PALETTE_SERVICE_ROUTE + '?' + urlencode(current_source_binding))
    current_generation_number = current_catalog_record['generation']
    if current_generation_number != current_request_payload['generation']:
        raise ValueError('팔레트 목록을 다시 불러오세요.')
    if current_action_name == 'usage':
        return dict(usage={current_path_name: {current_reference_name: len(current_position_list)
            for current_reference_name, current_position_list in current_map_usage.items()}
            for current_path_name, current_map_usage in current_catalog_record['usage'].items()})
    current_document_path = current_request_payload['path']
    if current_document_path not in current_catalog_record['usage']:
        raise ValueError('이 팔레트를 참조하는 맵을 선택하세요.')
    if current_action_name == 'positions':
        return dict(positions=current_catalog_record['usage'][current_document_path])
    target_id = current_request_payload.get('targetId', current_source_binding['id'])
    replacement = current_request_payload.get('replacement')
    current_target_palette = next((current_item for current_item in current_catalog_record['palettes']
        if current_item['id'] == target_id and current_item['version'] == current_request_payload['targetVersion']), None)
    same_binding = target_id == current_source_binding['id'] and current_request_payload['targetVersion'] == current_source_binding['version']
    if not current_target_palette or same_binding != bool(replacement):
        raise ValueError('다른 버전을 선택하세요.')
    current_edit_response = execute_content_api_request('GET', '/internal/v1/content/map-palette-document?' +
                                                        urlencode(dict(path=current_document_path)))
    current_ledger_record = read_map_ledger(current_asset_root)
    if (current_edit_response['generation'] != current_generation_number or not current_ledger_record
            or current_ledger_record[1].get(current_document_path) != current_edit_response['revision']):
        raise ValueError('맵 수정 번호 또는 DB 세대가 다릅니다.')
    current_edit_record = current_edit_response['paletteDocument']
    current_alias_names = [current_name for current_name, current_binding in current_edit_record['bindings'].items()
                           if current_binding == current_source_binding]
    if len(current_alias_names) != 1:
        raise ValueError('맵의 팔레트 별칭을 하나로 결정할 수 없습니다.')
    current_alias_name = current_alias_names[0]
    if not same_binding and any(binding == dict(id=target_id, version=current_target_palette['version'])
                                for binding in current_edit_record['bindings'].values()):
        raise ValueError('이 맵의 다른 별칭이 이미 해당 버전을 사용합니다.')
    if not same_binding:
        source = next(item for item in current_catalog_record['palettes']
                      if item['id'] == current_source_binding['id'] and item['version'] == current_source_binding['version'])
        if source['kind'] != current_target_palette['kind']:
            raise ValueError('같은 종류의 팔레트를 선택하세요.')
        for ref in current_catalog_record['usage'][current_document_path]:
            name = ref.split('.', 1)[1]
            old, new = source['entries'][name], current_target_palette['entries'].get(name, {})
            if not new or old.get('layer') != new.get('layer') or old.get('terrainId') != new.get('terrainId'):
                raise ValueError('항목 레이어나 지형 의미가 다릅니다. ' + name)
    current_document_value, current_change_list = project_palette_change(current_edit_record,
        current_ledger_record[0][current_document_path], current_alias_name, current_target_palette, replacement)
    current_edit_record['bindings'][current_alias_name] = dict(id=target_id, version=current_target_palette['version'])
    validate_palette_placement(current_asset_root, current_ledger_record[0], current_document_path, current_document_value)
    current_change_record = dict(path=current_document_path, revision=current_edit_response['revision'],
                                 document=current_document_value, paletteDocument=current_edit_record)
    current_save_request = dict(expectedGeneration=current_generation_number, documents=[current_change_record])
    current_preview_token = sha256(canonical_map_bytes(current_save_request)).hexdigest()
    if current_action_name == 'preview':
        return dict(token=current_preview_token, changes=current_change_list)
    if current_request_payload.get('token') != current_preview_token:
        raise ValueError('변경 내용을 다시 확인하세요.')
    current_save_request['requestId'] = 'palette-' + current_preview_token
    return save_published_map_changes(current_asset_root, PurePosixPath(current_document_path).stem, current_save_request)
