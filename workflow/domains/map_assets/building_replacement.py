"""건물 ID와 표시 속성을 유지하는 PNG 교체."""
from workflow.common.building_contract import TOWN_BUILDING_PATTERN
from workflow.common.asset_contract import ASSET_REPOSITORY_NAME
from workflow.domains.map_assets.source_contract import LOCK_DIGEST_FIELD, RETIRED_LIFECYCLE_STATUS
import base64
import fcntl
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import re
from uuid import uuid4

from PIL import Image
import yaml

from workflow.common.asset_registrations import RegistrationEdit, registration_edit
from workflow.common.map_tile_assets import load_registered_tiles
from workflow.common.registration_files import registration_files
from workflow.common.strict_yaml import UniqueConfigLoader
from workflow.domains.map_assets.building_editor import load_building_editor_catalog


def decode_building_png(encoded_image_data):
    if not isinstance(encoded_image_data, str) or len(encoded_image_data) > 4*((16*1024**2+2)//3):
        raise ValueError('16 MiB 이하의 PNG가 필요합니다.')
    try:
        candidate_image_bytes = base64.b64decode(encoded_image_data, validate=True)
    except ValueError as invalid_image_encoding:
        raise ValueError('PNG 입력 형식 오류') from invalid_image_encoding
    if not 0 < len(candidate_image_bytes) <= 16*1024**2:
        raise ValueError('PNG 크기 제한 초과')
    try:
        with Image.open(io.BytesIO(candidate_image_bytes), formats=['PNG']) as candidate_image_file:
            if max(candidate_image_file.size) > 512 or 'A' not in candidate_image_file.getbands() or candidate_image_file.is_animated:
                raise ValueError('512px 이하의 투명 단일 PNG가 필요합니다.')
            if candidate_image_file.getchannel('A').getextrema() != (0, 255):
                raise ValueError('투명 배경과 불투명 건물이 필요합니다.')
            return candidate_image_bytes, candidate_image_file.size
    except (OSError, Image.DecompressionBombError) as invalid_png_error:
        raise ValueError('읽을 수 있는 512px 이하 PNG를 선택하세요.') from invalid_png_error


def prepare_building_lock(asset_repository_root, relative_image_path, original_image_hash, candidate_image_hash):
    frontend_source_root = Path(os.environ.get('SLIME_FRONTEND_ROOT', asset_repository_root.parent/'slime-frontend'))
    if not frontend_source_root.exists():
        return {}
    sprite_lock_path = frontend_source_root/'sprite-assets.lock.yaml'
    if sprite_lock_path.resolve() != sprite_lock_path.absolute() or not sprite_lock_path.is_file():
        raise ValueError('스프라이트 잠금 경로를 확인하세요.')
    original_lock_bytes = sprite_lock_path.read_bytes()
    original_lock_document = yaml.load(original_lock_bytes, Loader=UniqueConfigLoader)
    if original_lock_document.get('repository') != ASSET_REPOSITORY_NAME or original_lock_document.get('schema_version') != 1:
        raise ValueError('스프라이트 잠금 형식 오류')
    matching_lock_rows = [current_lock_row for current_lock_row in original_lock_document['files']
                          if current_lock_row['source_path'] == relative_image_path]
    if not matching_lock_rows:
        return {}
    if len(matching_lock_rows) != 1 or matching_lock_rows[0][LOCK_DIGEST_FIELD] != original_image_hash:
        raise ValueError('건물 원본과 스프라이트 잠금이 일치하지 않습니다.')
    # 같은 PNG를 다른 ID도 쓸 수 있으므로 대상 행만 갱신한다.
    matching_lock_rows[0][LOCK_DIGEST_FIELD] = candidate_image_hash
    original_lock_text = original_lock_bytes.decode()
    original_lock_tree = yaml.compose(original_lock_text, Loader=UniqueConfigLoader)
    lock_record_nodes = dict((key_node.value, value_node) for key_node, value_node in original_lock_tree.value)['files']
    target_lock_node = lock_record_nodes.value[original_lock_document['files'].index(matching_lock_rows[0])]
    target_hash_node = next(value_node for key_node,value_node in target_lock_node.value if key_node.value == LOCK_DIGEST_FIELD)
    updated_lock_bytes = (original_lock_text[:target_hash_node.start_mark.index] + candidate_image_hash +
                          original_lock_text[target_hash_node.end_mark.index:]).encode()
    if yaml.load(updated_lock_bytes, Loader=UniqueConfigLoader) != original_lock_document:
        raise ValueError('스프라이트 잠금의 대상 해시만 변경할 수 있습니다.')
    return {sprite_lock_path: (original_lock_bytes, updated_lock_bytes)}


def replace_building_image(current_request_payload, *, preview_only_mode):
    required_request_keys = {'texture', 'imageBase64'}
    if not preview_only_mode:
        required_request_keys.add('reviewSha256')
    if not isinstance(current_request_payload, dict) or set(current_request_payload) != required_request_keys:
        raise ValueError('건물 교체 입력 필드를 확인하세요.')
    current_building_id = current_request_payload['texture']
    if not isinstance(current_building_id, str) or not re.fullmatch(TOWN_BUILDING_PATTERN, current_building_id):
        raise ValueError('도시 건물만 교체할 수 있습니다. 공용 결계탑은 제외됩니다.')
    candidate_image_bytes, (candidate_image_width, candidate_image_height) = decode_building_png(current_request_payload['imageBase64'])
    candidate_image_hash = sha256(candidate_image_bytes).hexdigest()
    asset_repository_root, _ = load_registered_tiles()
    relative_image_path = 'assets/buildings/'+current_building_id+'.png'
    original_image_path = asset_repository_root/relative_image_path
    ledger_state_directory = asset_repository_root/'.local/content-ledger'
    ledger_state_directory.mkdir(parents=True, exist_ok=True)
    with registration_edit(asset_repository_root), (ledger_state_directory/'sync.lock').open('a') as sync_lock_stream:
        fcntl.flock(sync_lock_stream, fcntl.LOCK_EX)
        current_building_catalog = load_building_editor_catalog({})
        current_building_row = next((building_catalog_row for building_catalog_row in current_building_catalog['assets']
                                     if building_catalog_row['texture'] == current_building_id), None)
        if not current_building_row or original_image_path.resolve() != original_image_path:
            raise ValueError('활성 건물과 원본 경로를 확인하세요.')
        current_registry_edit = RegistrationEdit.open(asset_repository_root)
        current_registry_document, immutable_image_paths = current_registry_edit.read_image_catalog()
        if relative_image_path in immutable_image_paths:
            raise ValueError('불변 이미지 버전은 교체할 수 없습니다.')
        current_registry_row = next((registered_asset_row for registered_asset_row in current_registry_document['assets']
                                     if registered_asset_row['path'] == relative_image_path), None)
        original_image_bytes = original_image_path.read_bytes()
        original_image_hash = sha256(original_image_bytes).hexdigest()
        if (not current_registry_row or current_registry_row['source'].get('lifecycle_status') == RETIRED_LIFECYCLE_STATUS
                or original_image_hash != current_registry_row['sha256'] or original_image_hash != current_building_row['imageSha256']):
            raise ValueError('등록 정보가 바뀌었습니다. 목록을 다시 읽으세요.')
        if original_image_hash == candidate_image_hash:
            raise ValueError('현재 이미지와 동일합니다. 목록에서 적용 상태를 확인하세요.')
        for current_map_usage in current_building_row['maps']:
            projected_image_width = (current_map_usage['width'] + current_map_usage['height'])*40*1.04/current_map_usage['contentWidth']
            if projected_image_width*candidate_image_height/candidate_image_width + current_building_row['properties'].get('displayHeightAdjustment', 0) <= 0:
                raise ValueError('기존 높이 보정값을 적용할 수 없는 이미지입니다.')
        pending_lock_files = prepare_building_lock(asset_repository_root, relative_image_path, original_image_hash, candidate_image_hash)
        replacement_review_data = {
            'texture': current_building_id, 'generation': current_building_catalog['generation'],
            'before': {current_field_name: current_registry_row[current_field_name] for current_field_name in ('sha256','width','height')},
            'after': dict(sha256=candidate_image_hash, width=candidate_image_width, height=candidate_image_height),
            'maps': current_building_row['maps'], 'properties': current_building_row['properties'],
            'frontendLock': bool(pending_lock_files),
        }
        replacement_review_hash = sha256(json.dumps(replacement_review_data, sort_keys=True, allow_nan=False).encode()).hexdigest()
        if preview_only_mode:
            return dict(replacement_review_data, reviewSha256=replacement_review_hash)
        if current_request_payload['reviewSha256'] != replacement_review_hash:
            raise ValueError('교체 검토값이 일치하지 않습니다. 목록과 후보를 다시 확인하세요.')
        replacement_backup_directory = ledger_state_directory/'building-replacements'/uuid4().hex
        replacement_backup_directory.mkdir(parents=True)
        (replacement_backup_directory/'original.png').write_bytes(original_image_bytes)
        (replacement_backup_directory/'registration.json').write_text(json.dumps(current_registry_row, ensure_ascii=False))
        (replacement_backup_directory/'review.json').write_text(json.dumps(replacement_review_data, ensure_ascii=False))
        current_registry_row.update(replacement_review_data['after'])
        with registration_files({original_image_path: (original_image_bytes, candidate_image_bytes), **pending_lock_files}):
            current_registry_edit.write_text(json.dumps(current_registry_document, ensure_ascii=False))
        return dict(replacement_review_data, saved=True, backupId=replacement_backup_directory.name, reviewSha256=replacement_review_hash)
