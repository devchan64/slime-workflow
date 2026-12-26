"""팔레트 버전을 등록하고 선택한 맵 한 개의 외형만 교체한다."""

from copy import deepcopy
from hashlib import sha256
from pathlib import PurePosixPath
from urllib.parse import urlencode

from slime_engine.battlefield import (
    EXPLICIT_LAYOUT, OBJECTS, OBSTACLE_LAYOUT, validate_explicit_field, validate_obstacle_links,
)
from slime_engine.terrain import elevation_grid
from workflow.common.map_ledger import canonical_map_bytes, read_map_ledger
from workflow.domains.map_assets.database_client import execute_content_api_request
from workflow.domains.map_assets.database_snapshot import execute_content_snapshot_cycle
from workflow.common.map_palette_actions import (
    PALETTE_BINDING_ACTIONS,
    PALETTE_LIST_ACTION,
    PALETTE_POSITIONS_ACTION,
    PALETTE_PREVIEW_ACTION,
    PALETTE_REGISTER_ACTION,
    PALETTE_USAGE_ACTION,
)
from workflow.domains.map_assets.map_ledger_save import (
    BATTLEFIELD_DOCUMENT_PREFIX,
    SPRITE_PROPERTIES_PATH,
    MapPublicationTimeout,
    configured_map_repository,
    save_published_map_changes,
    wait_for_map_publication,
)

PALETTE_SERVICE_ROUTE = '/internal/v1/content/map-palettes'
PALETTE_DOCUMENT_ROUTE = '/internal/v1/content/map-palette-document'
PALETTE_REQUEST_PREFIX = 'palette-'
CITY_LAYOUT_PREFIX = 'city_layouts/'
FIELD_TILE_PREFIX = 'field_tiles/'
FIELD_TERRAIN_PREFIX = 'terrain/maps/'
CLIFF_REFERENCE_FIELD = 'cliffEntryRef'
CLIFF_TEXTURE_FIELD = 'cliffTextureKey'
ENTRY_REFERENCE_FIELD = 'entryRef'
ENTRY_TEXTURE_FIELD = 'textureKey'

PALETTE_TEXTURE_COLLECTIONS = ('objects', 'groundOverrides', 'groundDecals', 'cliffOverrides')


def project_palette_change(
    current_edit_record, current_source_document, current_alias_name, current_target_palette, replacement=None
):
    """원장의 실행 문서에서 선택한 별칭에 해당하는 텍스처만 바꾼다. DB가 전체 복원 결과를 재검증한다."""
    current_document_value = deepcopy(current_source_document)
    current_change_list = []
    current_entry_catalog = current_target_palette['entries']

    if replacement is not None and (
        not isinstance(replacement, dict)
        or set(replacement) != {'reference', 'index', 'entry'}
        or type(replacement['index']) is not int
        or replacement['index'] < 0
        or not isinstance(replacement['entry'], str)
        or not isinstance(replacement['reference'], str)
        or replacement['reference'] == current_alias_name + '.' + replacement['entry']
    ):
        raise ValueError('교체할 배치와 다른 항목을 선택하세요.')
    matching_slot_count = 0
    replaced_slot_count = 0

    def update_texture_slot(
        current_edit_slot, current_runtime_slot, current_reference_name, current_texture_name
    ):
        nonlocal matching_slot_count, replaced_slot_count
        current_reference_value = current_edit_slot.get(current_reference_name, '')
        if not current_reference_value.startswith(current_alias_name + '.'):
            return
        current_entry_name = current_reference_value.split('.', 1)[1]
        if replacement and current_reference_value == replacement['reference']:
            if matching_slot_count == replacement['index']:
                selected_palette_entry = current_entry_catalog.get(replacement['entry'], {})
                original_palette_entry = current_entry_catalog.get(current_entry_name, {})
                if not selected_palette_entry.get(ENTRY_TEXTURE_FIELD) or selected_palette_entry.get(
                    'layer'
                ) != original_palette_entry.get('layer'):
                    raise ValueError('같은 레이어의 외형 항목을 선택하세요.')
                current_entry_name = replacement['entry']
                current_edit_slot[current_reference_name] = current_alias_name + '.' + current_entry_name
                replaced_slot_count += 1
            matching_slot_count += 1
        current_target_key = current_entry_catalog.get(current_entry_name, {}).get(ENTRY_TEXTURE_FIELD)
        if not current_target_key:
            raise ValueError('새 팔레트에 외형 항목이 없습니다. ' + current_entry_name)
        if current_runtime_slot[current_texture_name] != current_target_key:
            current_change_list.append(
                dict(
                    entry=current_entry_name,
                    position=current_runtime_slot.get('position'),
                    id=current_runtime_slot.get('id'),
                    before=current_runtime_slot[current_texture_name],
                    after=current_target_key,
                )
            )
            current_runtime_slot[current_texture_name] = current_target_key

    current_edit_data = current_edit_record['document']['data']
    current_runtime_data = current_document_value['data']
    update_texture_slot(current_edit_data, current_runtime_data, CLIFF_REFERENCE_FIELD, CLIFF_TEXTURE_FIELD)
    for current_collection_name in PALETTE_TEXTURE_COLLECTIONS:
        for current_edit_slot, current_runtime_slot in zip(
            current_edit_data.get(current_collection_name, []),
            current_runtime_data.get(current_collection_name, []),
            strict=True,
        ):
            update_texture_slot(
                current_edit_slot, current_runtime_slot, ENTRY_REFERENCE_FIELD, ENTRY_TEXTURE_FIELD
            )
    if replacement and replaced_slot_count != 1:
        raise ValueError('교체할 배치 위치를 다시 선택하세요.')
    return current_document_value, current_change_list


def validate_palette_placement(root, documents, path, candidate):
    """외형만 바꿀 때도 지도 편집기의 점유 및 이동 검사를 적용한다."""
    from workflow.common.sprite_display_properties import (
        apply_sprite_display_properties,
        collect_billboard_blocked_cells,
        validate_sprite_display_properties,
    )
    from workflow.domains.map_assets.city_layout_validation import validate_content_city_document
    from workflow.domains.map_assets.placement import battlefield_placement_warning, validate_scenery_object_collisions

    battlefield = path.startswith(BATTLEFIELD_DOCUMENT_PREFIX)
    data = candidate['data']
    if battlefield and data.get(OBSTACLE_LAYOUT) != EXPLICIT_LAYOUT:
        return  # 이전 형식은 기존 저장 시점의 서버 검증을 유지한다.
    from workflow.maintenance.sync_billboard_catalog import load_unique_yaml_document

    current_sprite_properties = validate_sprite_display_properties(
        load_unique_yaml_document(root / SPRITE_PROPERTIES_PATH)['data']
    )
    if battlefield:
        columns, rows, blocked = validate_explicit_field(data)
        validate_obstacle_links(data, blocked)
        elevation_grid(data, columns, rows)
        # 전투필드는 빌보드 전체가 아니라 명시적으로 연결된 칸만 차단한다.
        for record in data.get(OBJECTS, []):
            warning = battlefield_placement_warning(record, current_sprite_properties, blocked, bounds=(columns, rows))
            if warning:
                raise ValueError(warning)
        return
    if path.startswith(CITY_LAYOUT_PREFIX):
        validate_content_city_document(current_sprite_properties, candidate)
    elif path.startswith(FIELD_TILE_PREFIX):
        from workflow.domains.map_assets.editor import preview_field_elevations

        current_field_terrain = documents[path.replace(FIELD_TILE_PREFIX, FIELD_TERRAIN_PREFIX, 1)]['data']
        validate_scenery_object_collisions(
            candidate['data'].get('objects', []),
            current_sprite_properties,
            preview_field_elevations(current_field_terrain),
        )
    else:
        raise ValueError('팔레트를 적용할 수 없는 맵입니다.')

    def collect_blocked_cells(current_map_document):
        current_map_data = deepcopy(current_map_document['data'])
        apply_sprite_display_properties(current_map_data, current_sprite_properties)
        return collect_billboard_blocked_cells(current_map_data.get('objects', []))

    if collect_blocked_cells(documents[path]) != collect_blocked_cells(candidate):
        raise ValueError('외형 교체로 이동 차단 칸이 달라집니다. 지도 편집에서 배치를 조정하세요.')


def register_palette_version(current_request_payload):
    """등록은 한 번만 요청한다. 응답 세대가 발행된 뒤 같은 세대의 실행 파일을 동기화한다."""
    current_result_record = execute_content_api_request(
        'POST',
        PALETTE_SERVICE_ROUTE,
        dict(
            expectedGeneration=current_request_payload['generation'],
            palette=current_request_payload['palette'],
        ),
    )
    current_generation_number = current_result_record['generation']
    try:
        wait_for_map_publication(current_generation_number)
    except MapPublicationTimeout as current_timeout_error:
        raise RuntimeError(
            '버전 등록 후 원장 발행 대기 시간 초과. DB 동기화 상태를 확인하세요.'
        ) from current_timeout_error
    current_sync_result = execute_content_snapshot_cycle(
        None, expected_map_generation=current_generation_number, expected_map_sources={}
    )
    if (
        not current_sync_result.get('ledgerSynced')
        or current_sync_result.get('generation') != current_generation_number
    ):
        raise RuntimeError('등록된 팔레트의 원장 동기화를 확인하세요.')
    return current_result_record


def validate_palette_version_change(
    current_catalog_record, current_document_path, current_source_binding, current_target_palette
):
    """버전을 바꿔도 맵에서 사용 중인 항목의 레이어와 지형 의미는 유지한다."""
    current_source_palette = next(
        current_palette_item
        for current_palette_item in current_catalog_record['palettes']
        if current_palette_item['id'] == current_source_binding['id']
        and current_palette_item['version'] == current_source_binding['version']
    )
    if current_source_palette['kind'] != current_target_palette['kind']:
        raise ValueError('같은 종류의 팔레트를 선택하세요.')
    for current_entry_reference in current_catalog_record['usage'][current_document_path]:
        current_entry_name = current_entry_reference.split('.', 1)[1]
        previous_palette_entry, target_palette_entry = (
            current_source_palette['entries'][current_entry_name],
            current_target_palette['entries'].get(current_entry_name, {}),
        )
        if (
            not target_palette_entry
            or previous_palette_entry.get('layer') != target_palette_entry.get('layer')
            or previous_palette_entry.get('terrainId') != target_palette_entry.get('terrainId')
        ):
            raise ValueError('항목 레이어나 지형 의미가 다릅니다. ' + current_entry_name)


def prepare_palette_change(
    current_asset_root, current_request_payload, current_catalog_record, current_source_binding
):
    """미리보기와 적용에서 같은 세대·리비전의 변경 요청을 만들어 확인 토큰을 비교할 수 있게 한다."""
    current_document_path = current_request_payload['path']
    current_generation_number = current_catalog_record['generation']
    target_palette_identifier = current_request_payload.get('targetId', current_source_binding['id'])
    requested_placement_change = current_request_payload.get('replacement')
    current_target_palette = next(
        (
            current_palette_item
            for current_palette_item in current_catalog_record['palettes']
            if current_palette_item['id'] == target_palette_identifier
            and current_palette_item['version'] == current_request_payload['targetVersion']
        ),
        None,
    )
    uses_same_binding = (
        target_palette_identifier == current_source_binding['id']
        and current_request_payload['targetVersion'] == current_source_binding['version']
    )
    if not current_target_palette or uses_same_binding != bool(requested_placement_change):
        raise ValueError('다른 버전을 선택하세요.')
    current_edit_response = execute_content_api_request(
        'GET', PALETTE_DOCUMENT_ROUTE + '?' + urlencode(dict(path=current_document_path))
    )
    current_ledger_record = read_map_ledger(current_asset_root)
    if (
        current_edit_response['generation'] != current_generation_number
        or not current_ledger_record
        or current_ledger_record[1].get(current_document_path) != current_edit_response['revision']
    ):
        raise ValueError('맵 수정 번호 또는 DB 세대가 다릅니다.')
    current_edit_record = current_edit_response['paletteDocument']
    current_alias_names = [
        current_binding_name
        for current_binding_name, current_binding_value in current_edit_record['bindings'].items()
        if current_binding_value == current_source_binding
    ]
    if len(current_alias_names) != 1:
        raise ValueError('맵의 팔레트 별칭을 하나로 결정할 수 없습니다.')
    current_alias_name = current_alias_names[0]
    target_palette_binding = dict(id=target_palette_identifier, version=current_target_palette['version'])
    if not uses_same_binding:
        if target_palette_binding in current_edit_record['bindings'].values():
            raise ValueError('이 맵의 다른 별칭이 이미 해당 버전을 사용합니다.')
        validate_palette_version_change(
            current_catalog_record, current_document_path, current_source_binding, current_target_palette
        )
    current_document_value, current_change_list = project_palette_change(
        current_edit_record,
        current_ledger_record[0][current_document_path],
        current_alias_name,
        current_target_palette,
        requested_placement_change,
    )
    current_edit_record['bindings'][current_alias_name] = target_palette_binding
    validate_palette_placement(
        current_asset_root, current_ledger_record[0], current_document_path, current_document_value
    )
    current_change_record = dict(
        path=current_document_path,
        revision=current_edit_response['revision'],
        document=current_document_value,
        paletteDocument=current_edit_record,
    )
    current_save_request = dict(
        expectedGeneration=current_generation_number, documents=[current_change_record]
    )
    return current_save_request, current_change_list


def preview_or_apply_palette_change(
    current_asset_root, current_request_payload, current_catalog_record, current_source_binding
):
    """적용 시에도 저장 요청을 다시 만들어 미리보기와 일치할 때만 DB에 전달한다."""
    current_save_request, current_change_list = prepare_palette_change(
        current_asset_root, current_request_payload, current_catalog_record, current_source_binding
    )
    current_preview_token = sha256(canonical_map_bytes(current_save_request)).hexdigest()
    if current_request_payload['action'] == PALETTE_PREVIEW_ACTION:
        return dict(token=current_preview_token, changes=current_change_list)
    if current_request_payload.get('token') != current_preview_token:
        raise ValueError('변경 내용을 다시 확인하세요.')
    current_save_request['requestId'] = PALETTE_REQUEST_PREFIX + current_preview_token
    return save_published_map_changes(
        current_asset_root, PurePosixPath(current_request_payload['path']).stem, current_save_request
    )


def execute_palette_editor_command(current_request_payload):
    current_asset_root = configured_map_repository()
    if current_asset_root is None:
        raise ValueError('팔레트 편집에는 에셋 DB와 맵 원장 연결이 필요합니다.')
    current_action_name = current_request_payload.get('action')
    if current_action_name == PALETTE_LIST_ACTION:
        return execute_content_api_request('GET', PALETTE_SERVICE_ROUTE)
    if current_action_name == PALETTE_REGISTER_ACTION:
        return register_palette_version(current_request_payload)
    if current_action_name not in PALETTE_BINDING_ACTIONS:
        raise ValueError('지원하지 않는 팔레트 명령입니다.')
    current_source_binding = dict(
        id=current_request_payload['id'], version=current_request_payload['version']
    )
    current_catalog_record = execute_content_api_request(
        'GET', PALETTE_SERVICE_ROUTE + '?' + urlencode(current_source_binding)
    )
    current_generation_number = current_catalog_record['generation']
    if current_generation_number != current_request_payload['generation']:
        raise ValueError('팔레트 목록을 다시 불러오세요.')
    if current_action_name == PALETTE_USAGE_ACTION:
        return dict(
            usage={
                current_path_name: {
                    current_reference_name: len(current_position_list)
                    for current_reference_name, current_position_list in current_map_usage.items()
                }
                for current_path_name, current_map_usage in current_catalog_record['usage'].items()
            }
        )
    current_document_path = current_request_payload['path']
    if current_document_path not in current_catalog_record['usage']:
        raise ValueError('이 팔레트를 참조하는 맵을 선택하세요.')
    if current_action_name == PALETTE_POSITIONS_ACTION:
        return dict(positions=current_catalog_record['usage'][current_document_path])
    return preview_or_apply_palette_change(
        current_asset_root, current_request_payload, current_catalog_record, current_source_binding
    )
