"""등록된 정적 맵 이미지의 원본 크기 변경과 해시 동기화."""
from workflow.common.building_contract import REGISTER_BUILDING, RETIRE_BUILDING
from workflow.common.asset_contract import ASSET_REPOSITORY_NAME
from workflow.domains.map_assets.database_contract import DATABASE_ROUTES
from workflow.common.content_storage import uses_content_database
from workflow.common.asset_registrations import registration_edit, RegistrationEdit, RegistrationPending, commit_registration, physical_files
import fcntl
from contextlib import contextmanager
import hashlib
import io
import json
import os
import re
import uuid
import yaml
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image
from workflow.common.map_tile_assets import load_registered_tiles, resolve_registered_asset

RESIZE_ALLOWED_SIZES = (64, 128, 256, 384, 512)
RESIZE_STORAGE_DIRECTORY = Path(__file__).resolve().parents[3] / '.tmp/map-asset-resize'


def update_image_consumer_hashes(current_lock_text,current_source_path,current_before_hash,current_after_hash):
    """같은 원본을 참조하는 잠금만 갱신하고 다른 원본의 동일 해시는 보존한다."""
    return update_consumer_hashes(current_lock_text, {current_source_path: (current_before_hash, current_after_hash)})


def update_consumer_hashes(current_lock_text, changes):
    # 일괄 편집에서도 잠금마다 한 번만 구문 분석하고 원본 경로별 해시를 확인한다.
    if any(isinstance(current_event_value,yaml.AliasEvent) for current_event_value in yaml.parse(current_lock_text,Loader=yaml.SafeLoader)):
        raise ValueError('이미지 잠금의 YAML 별칭은 지원하지 않습니다.')
    current_root_node=yaml.compose(current_lock_text,Loader=yaml.SafeLoader)
    if not isinstance(current_root_node,yaml.MappingNode):raise ValueError('이미지 잠금 형식 오류')
    current_root_fields={}
    for current_key_node,current_value_node in current_root_node.value:
        if not isinstance(current_key_node,yaml.ScalarNode) or current_key_node.value in current_root_fields:raise ValueError('이미지 잠금 중복 키 오류')
        current_root_fields[current_key_node.value]=current_value_node
    if (
        set(current_root_fields) != {'schema_version', 'repository', 'files'}
        or not isinstance(current_root_fields['schema_version'], yaml.ScalarNode)
        or current_root_fields['schema_version'].tag != 'tag:yaml.org,2002:int'
        or current_root_fields['schema_version'].value != '1'
        or not isinstance(current_root_fields['repository'], yaml.ScalarNode)
        or current_root_fields['repository'].tag != 'tag:yaml.org,2002:str'
        or current_root_fields['repository'].value != ASSET_REPOSITORY_NAME
    ):
        raise ValueError('이미지 잠금 스키마 오류')
    current_entries_node=current_root_fields.get('files')
    if not isinstance(current_entries_node,yaml.SequenceNode):raise ValueError('이미지 잠금 목록 오류')
    current_replacements=[]
    current_logical_paths=set()
    for current_entry_node in current_entries_node.value:
        if not isinstance(current_entry_node,yaml.MappingNode):raise ValueError('이미지 잠금 항목 오류')
        current_entry_fields={}
        for current_key_node,current_value_node in current_entry_node.value:
            if not isinstance(current_key_node,yaml.ScalarNode) or current_key_node.value in current_entry_fields:raise ValueError('이미지 잠금 중복 필드 오류')
            current_entry_fields[current_key_node.value]=current_value_node
        if set(current_entry_fields)!={'path','source_path','sha256'}:raise ValueError('이미지 잠금 항목 필드 오류')
        current_path_node=current_entry_fields['path']
        current_source_node=current_entry_fields['source_path']
        current_hash_node=current_entry_fields['sha256']
        if any(not isinstance(current_node_value,yaml.ScalarNode) or current_node_value.tag!='tag:yaml.org,2002:str' for current_node_value in (current_path_node,current_source_node,current_hash_node)):raise ValueError('이미지 잠금 값 형식 오류')
        for current_path_text in (current_path_node.value,current_source_node.value):
            if not current_path_text.startswith('assets/') or Path(current_path_text).as_posix()!=current_path_text or any(current_component in ('','.','..') for current_component in current_path_text.split('/')) or any(ord(current_character)<32 for current_character in current_path_text) or '\\' in current_path_text or ':' in current_path_text:raise ValueError('이미지 잠금 경로 오류')
        if not re.fullmatch(r'[a-f0-9]{64}',current_hash_node.value):raise ValueError('이미지 잠금 해시 형식 오류')
        if current_path_node.value in current_logical_paths:raise ValueError('이미지 잠금 경로 중복')
        current_logical_paths.add(current_path_node.value)
        if current_source_node.value not in changes:continue
        current_before_hash,current_after_hash=changes[current_source_node.value]
        if current_hash_node.value!=current_before_hash:raise ValueError('이미지 소비자 잠금 해시 불일치')
        current_replacements.append((current_hash_node.start_mark.index,current_hash_node.end_mark.index,current_after_hash))
    for current_start_index,current_end_index,current_after_hash in sorted(current_replacements,reverse=True):
        current_lock_text=current_lock_text[:current_start_index]+current_after_hash+current_lock_text[current_end_index:]
    return current_lock_text


@contextmanager
def resize_lock():
    with (RESIZE_STORAGE_DIRECTORY / 'resize.lock').open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def resize_registered_image(current_request_payload):
    if not isinstance(current_request_payload, dict) or set(current_request_payload) != {'path', 'sha256', 'size'}:
        raise ValueError('path, sha256, size가 필요합니다.')
    selected_asset_path = current_request_payload['path']
    selected_image_size = current_request_payload['size']
    if type(selected_image_size) is not int or selected_image_size not in RESIZE_ALLOWED_SIZES:
        raise ValueError('크기는 64, 128, 256, 384, 512 중 선택하세요.')
    if not isinstance(selected_asset_path, str):
        raise ValueError('원본 경로는 문자열이어야 합니다.')
    RESIZE_STORAGE_DIRECTORY.mkdir(parents=True, exist_ok=True)
    with resize_lock(), registration_edit():
        current_asset_root, current_asset_records = load_registered_tiles()
        current_prefix_name = next((current_prefix for current_prefix in ('assets/tiles', 'assets/billboards', 'assets/buildings') if selected_asset_path.startswith(current_prefix + '/')), None)
        if current_prefix_name is None:
            raise ValueError('맵 이미지 원본만 변경할 수 있습니다.')
        current_image_path, current_image_provenance = resolve_registered_asset(selected_asset_path, current_asset_root, current_asset_records, current_prefix_name)
        if current_image_path.suffix != '.png' or current_image_path.with_suffix('.animation.json').exists():
            raise ValueError('정적 PNG만 지원합니다. 애니메이션 시트는 프레임 편집기를 사용하세요.')
        if current_request_payload['sha256'] != current_image_provenance['sha256']:
            raise ValueError('원본이 변경되었습니다. 목록을 다시 읽고 미리보기를 확인하세요.')
        current_original_bytes = current_image_path.read_bytes()
        with Image.open(io.BytesIO(current_original_bytes)) as current_source_image:
            current_source_width, current_source_height = current_source_image.size
            if selected_image_size > max(current_source_image.size):
                raise ValueError('원본보다 확대할 수 없습니다. 축소 전 원본을 복원한 뒤 진행하세요.')
            current_scale_ratio = selected_image_size / max(current_source_image.size)
            current_target_size = (max(1, round(current_source_width * current_scale_ratio)), max(1, round(current_source_height * current_scale_ratio)))
            current_output_stream = io.BytesIO()
            current_source_image.convert('RGBA').resize(current_target_size, Image.Resampling.LANCZOS).save(current_output_stream, format='PNG')
        current_output_bytes = current_output_stream.getvalue()
        current_output_hash = hashlib.sha256(current_output_bytes).hexdigest()
        current_registry_path = RegistrationEdit.open(current_asset_root)
        current_registry_text = current_registry_path.read_text()
        current_entry_pattern = r'(?m)^- managementId: .*?(?=^- managementId: |\Z)'
        current_entry_count = 0
        def update_registry_entry(current_entry_match):
            nonlocal current_entry_count
            current_entry_text = current_entry_match[0]
            if '\n  path: ' + selected_asset_path + '\n' not in current_entry_text:
                return current_entry_text
            current_entry_count += 1
            current_entry_text = current_entry_text.replace(current_image_provenance['sha256'], current_output_hash)
            for current_dimension_name, current_dimension_value in zip(('width', 'height'), current_target_size):
                current_entry_text, current_dimension_count = re.subn(r'(?m)^  ' + current_dimension_name + r': \d+$', f'  {current_dimension_name}: {current_dimension_value}', current_entry_text)
                if not current_dimension_count:
                    current_entry_text = current_entry_text.replace('\n  path:', f'\n  {current_dimension_name}: {current_dimension_value}\n  path:')
            return current_entry_text
        current_registry_text = re.sub(current_entry_pattern, update_registry_entry, current_registry_text, flags=re.S)
        if current_entry_count != 1:
            raise ValueError('등록부 항목을 유일하게 확인할 수 없습니다.')
        current_pending_files = {current_image_path: current_output_bytes, current_registry_path: current_registry_text.encode()}
        current_frontend_root = Path(os.environ.get('SLIME_FRONTEND_ROOT', current_asset_root.parent / 'slime-frontend'))
        for current_lock_name in ('map-assets.lock.yaml', 'sprite-assets.lock.yaml'):
            current_lock_path = current_frontend_root / current_lock_name
            current_lock_text = current_lock_path.read_text()
            current_updated_lock=update_image_consumer_hashes(current_lock_text,selected_asset_path,current_image_provenance['sha256'],current_output_hash)
            if current_updated_lock!=current_lock_text:
                current_pending_files[current_lock_path]=current_updated_lock.encode()
        current_history_path = RESIZE_STORAGE_DIRECTORY / uuid.uuid4().hex
        current_history_path.mkdir()
        current_original_files = {current_file_path: current_file_path.read_bytes() for current_file_path in current_pending_files}
        (current_history_path / 'original.png').write_bytes(current_original_bytes)
        (current_history_path / 'request.json').write_text(json.dumps(current_request_payload))
        try:
            for current_file_path, current_file_bytes in physical_files(current_pending_files).items():
                current_temporary_path = current_file_path.with_name(current_file_path.name + '.resize-tmp')
                current_temporary_path.write_bytes(current_file_bytes)
                current_temporary_path.replace(current_file_path)
            commit_registration(current_pending_files)
        except RegistrationPending:
            raise
        except Exception:
            for current_file_path, current_file_bytes in physical_files(current_original_files).items():
                current_file_path.write_bytes(current_file_bytes)
            raise
        current_result_record = {'path': selected_asset_path, 'size': list(current_target_size), 'sha256': current_output_hash, 'history': current_history_path.name}
        (current_history_path / 'result.json').write_text(json.dumps(current_result_record))
        return current_result_record


MAP_EDITOR_POST_ROUTES = (
    '/map-assets/editor-palette-editor',
    '/map-assets/editor-register',
    '/map-assets/editor-building-list',
    '/map-assets/editor-building-save',
    '/map-assets/editor-building-register',
    '/map-assets/editor-building-retire',
    '/map-assets/editor-building-replace-preview',
    '/map-assets/editor-building-replace',
    '/map-assets/editor-effect-list',
    '/map-assets/editor-effect-load',
    '/map-assets/editor-effect-save',
    '/map-assets/editor-effect-register',
    '/map-assets/editor-effect-register-check',
    '/map-assets/editor-effect-register-reviewed',
    '/map-assets/editor-effect-replace',
    '/map-assets/resize',
    '/map-assets/anchor-save',
    '/map-assets/editor-list',
    '/map-assets/editor-preview',
    '/map-assets/editor-save',
    '/map-assets/editor-save-reviewed',
    '/map-assets/editor-crop-preview',
    '/map-assets/editor-crop',
    '/map-assets/editor-retire-preview',
    '/map-assets/editor-retire',
    '/map-assets/editor-map-edit-load',
    '/map-assets/editor-map-edit-preview',
    '/map-assets/editor-map-edit-save',
    '/map-assets/editor-city-edit-load',
    '/map-assets/editor-city-edit-preview',
    '/map-assets/editor-city-edit-save',
    *DATABASE_ROUTES,
)


def handle_map_resize_request(current_http_handler):
    from workflow.common.management_transport import send_management_json_response
    if current_http_handler.command != 'POST':
        return False
    request_path = urlsplit(current_http_handler.path).path
    if request_path not in MAP_EDITOR_POST_ROUTES:
        return False
    try:
        if request_path in DATABASE_ROUTES:
            from workflow.domains.map_assets.database_commands import execute_content_database_command
            from workflow.common.management_gateway import parse_management_request_json
            current_request_payload=parse_management_request_json(current_http_handler.rfile.read(int(current_http_handler.headers.get('Content-Length','0'))).decode())
            current_result_record=execute_content_database_command(DATABASE_ROUTES[request_path],current_request_payload)
            send_management_json_response(current_http_handler,200,current_result_record)
            return True
        current_request_payload = json.loads(current_http_handler.rfile.read(int(current_http_handler.headers['Content-Length'])))
        if '/editor-' in urlsplit(current_http_handler.path).path:
            from workflow.domains.map_assets.editor import load_editor_catalog, preview_editor_changes, save_editor_changes, save_reviewed_billboard_changes
            if uses_content_database():
                from workflow.domains.map_assets.database_editor import load_database_editor_catalog as load_editor_catalog, preview_database_editor_changes as preview_editor_changes, save_database_editor_changes as save_editor_changes
            from workflow.domains.map_assets.crop import preview_billboard_crop, save_billboard_crop
            from workflow.domains.map_assets.retirement import preview_billboard_retirement, execute_billboard_retirement
            if uses_content_database():
                from workflow.domains.map_assets.database_images import preview_database_image_crop as preview_billboard_crop, save_database_image_change as save_billboard_crop
                from workflow.domains.map_assets.database_retirement import preview_database_asset_retirement as preview_billboard_retirement, execute_database_asset_retirement as execute_billboard_retirement
            from workflow.domains.map_assets.registration import register_billboard_asset
            current_editor_handlers={'/map-assets/editor-register':register_billboard_asset,'/map-assets/editor-crop-preview':preview_billboard_crop,'/map-assets/editor-crop':save_billboard_crop,'/map-assets/editor-list':load_editor_catalog,'/map-assets/editor-preview':preview_editor_changes,'/map-assets/editor-save':save_editor_changes,'/map-assets/editor-retire-preview':preview_billboard_retirement,'/map-assets/editor-retire':execute_billboard_retirement}
            current_editor_handlers['/map-assets/editor-save-reviewed']=lambda current_payload_record:save_reviewed_billboard_changes(current_payload_record,preview_editor_changes,save_editor_changes)
            from workflow.domains.map_assets.building_editor import load_building_editor_catalog, save_building_editor_anchor, execute_building_lifecycle
            current_editor_handlers.update({
                '/map-assets/editor-building-list': load_building_editor_catalog,
                '/map-assets/editor-building-save': save_building_editor_anchor,
                '/map-assets/editor-building-register': lambda payload: execute_building_lifecycle(payload, REGISTER_BUILDING),
                '/map-assets/editor-building-retire': lambda payload: execute_building_lifecycle(payload, RETIRE_BUILDING),
            })
            from workflow.domains.map_assets.building_replacement import replace_building_image
            current_editor_handlers['/map-assets/editor-building-replace-preview'] = lambda current_request_data: replace_building_image(current_request_data, preview_only_mode=True)
            current_editor_handlers['/map-assets/editor-building-replace'] = lambda current_request_data: replace_building_image(current_request_data, preview_only_mode=False)
            from workflow.domains.map_assets.map_editor import load_map_editor_document, preview_map_editor_changes, save_map_editor_changes
            current_editor_handlers.update({'/map-assets/editor-map-edit-load':load_map_editor_document,'/map-assets/editor-map-edit-preview':preview_map_editor_changes,'/map-assets/editor-map-edit-save':save_map_editor_changes})
            from workflow.domains.map_assets.palette_editor import execute_palette_editor_command
            current_editor_handlers['/map-assets/editor-palette-editor'] = execute_palette_editor_command
            from workflow.domains.map_assets.city_editor import load_city_editor_document, preview_city_editor_changes, save_city_editor_changes
            current_editor_handlers.update({'/map-assets/editor-city-edit-load':load_city_editor_document,'/map-assets/editor-city-edit-preview':preview_city_editor_changes,'/map-assets/editor-city-edit-save':save_city_editor_changes})
            from workflow.domains.map_assets.effect_editor import execute_effect_editor_command, register_reviewed_effect_with_target, validate_effect_registration_conflicts
            current_editor_handlers['/map-assets/editor-effect-register-check']=validate_effect_registration_conflicts
            current_editor_handlers['/map-assets/editor-effect-register-reviewed']=register_reviewed_effect_with_target
            for current_effect_command in ('effect-list','effect-load','effect-save','effect-register','effect-replace'):
                current_editor_handlers['/map-assets/editor-'+current_effect_command]=lambda current_payload,current_command=current_effect_command:execute_effect_editor_command(current_command,current_payload)
            RESIZE_STORAGE_DIRECTORY.mkdir(parents=True, exist_ok=True)
            with resize_lock():
                current_result_record=current_editor_handlers[urlsplit(current_http_handler.path).path](current_request_payload)
        elif urlsplit(current_http_handler.path).path.endswith('/anchor-save'):

            from workflow.domains.map_assets.anchors import save_map_sprite_anchor
            if uses_content_database():
                from workflow.domains.map_assets.database_editor import save_database_sprite_anchor as save_map_sprite_anchor
            RESIZE_STORAGE_DIRECTORY.mkdir(parents=True, exist_ok=True)
            with resize_lock():
                current_result_record=save_map_sprite_anchor(current_request_payload)
        else:
            if uses_content_database() and 'texture' in current_request_payload:
                from workflow.domains.map_assets.database_images import resize_database_asset_image
                current_result_record=resize_database_asset_image(current_request_payload)
            else:
                current_result_record=resize_registered_image(current_request_payload)
        send_management_json_response(current_http_handler, 200, current_result_record)
    except Exception as current_resize_error:
        send_management_json_response(current_http_handler, 400, {'error': str(current_resize_error)})
    return True
