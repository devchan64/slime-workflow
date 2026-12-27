"""공용 표시 속성을 채택한 프런트엔드의 잠금 항목만 갱신한다."""
from hashlib import sha256
import yaml

from workflow.common.strict_yaml import UniqueConfigLoader

from workflow.common.asset_contract import ASSET_REPOSITORY_NAME
from workflow.domains.map_assets.source_contract import SPRITE_PROPERTIES_PATH

DISPLAY_PROPERTY_PATH = SPRITE_PROPERTIES_PATH


def prepare_display_lock(current_asset_root, current_original_files, current_pending_files, current_frontend_root=None):
    current_property_path = current_asset_root / DISPLAY_PROPERTY_PATH
    current_frontend_root = current_frontend_root or current_asset_root.parent / 'slime-frontend'
    current_lock_path = current_frontend_root / 'sprite-assets.lock.yaml'
    if current_property_path not in current_pending_files or not current_frontend_root.exists():
        return None
    if current_lock_path.resolve() != current_lock_path.absolute() or not current_lock_path.is_file():
        raise ValueError('프런트엔드 스프라이트 잠금 경로 오류')
    current_lock_bytes = current_lock_path.read_bytes()
    if current_original_files.get(current_lock_path, current_lock_bytes) != current_lock_bytes:
        raise ValueError('편집 중 프런트엔드 스프라이트 잠금 변경')
    current_planned_bytes = current_pending_files.get(current_lock_path, current_lock_bytes)
    current_lock_record = yaml.load(current_planned_bytes, Loader=UniqueConfigLoader)
    if (not isinstance(current_lock_record, dict) or set(current_lock_record) != {'files', 'schema_version', 'repository'}
            or current_lock_record['repository'] != ASSET_REPOSITORY_NAME or type(current_lock_record['schema_version']) is not int
            or current_lock_record['schema_version'] != 1 or not isinstance(current_lock_record['files'], list)):
        raise ValueError('프런트엔드 스프라이트 잠금 형식 오류')
    current_display_records = [current_file_record for current_file_record in current_lock_record['files']
                               if current_file_record.get('source_path') == DISPLAY_PROPERTY_PATH
                               or current_file_record.get('path') == DISPLAY_PROPERTY_PATH]
    current_old_hash = sha256(current_original_files[current_property_path]).hexdigest()
    current_new_hash = sha256(current_pending_files[current_property_path]).hexdigest()
    if not current_display_records:
        return None
    if (current_display_records != [dict(path=DISPLAY_PROPERTY_PATH, source_path=DISPLAY_PROPERTY_PATH, sha256=current_old_hash)]
            or current_planned_bytes.count(current_old_hash.encode()) != 1):
        raise ValueError('프런트엔드 표시 속성 잠금 불일치')
    current_original_files[current_lock_path] = current_lock_bytes
    current_pending_files[current_lock_path] = current_planned_bytes.replace(current_old_hash.encode(), current_new_hash.encode())
    return current_lock_path
