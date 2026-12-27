"""DB 이미지 이력과 공개 빌보드 등록·소비자 참조를 분리한다."""
from workflow.common.asset_contract import ASSET_REPOSITORY_NAME
from workflow.domains.map_assets.source_contract import PREVIOUS_REGISTRATIONS_FIELD, RETIRED_LIFECYCLE_STATUS
from copy import deepcopy
from hashlib import sha256
import re

import yaml

from workflow.common.strict_yaml import UniqueConfigLoader


def billboard_image_version(source_file_record):
    source_image_path = source_file_record['path']
    source_image_hash = source_file_record['sha256']
    if (not isinstance(source_image_hash, str) or not re.fullmatch('[0-9a-f]{64}', source_image_hash)
            or source_image_path != f'assets/billboards/versions/{source_image_hash}.png'):
        raise ValueError('불변 빌보드 이미지 경로 오류')
    return 'source-sha256-' + source_image_hash


def update_billboard_registration(asset_repository_root, registration_entry, database_image_record, texture_key_name):
    """기존 등록을 한 번씩 평탄하게 보관한다. 같은 발행을 반복해도 이력은 늘지 않는다."""
    if registration_entry['version'] not in ('main', 'v1') or registration_entry['source'].get('lifecycle_status') == RETIRED_LIFECYCLE_STATUS:
        raise ValueError('활성 빌보드 v1 등록 필요 ' + texture_key_name)
    if registration_entry['path'] == database_image_record['path']:
        if (registration_entry['source'].get('billboardImageVersion', 'v1') != database_image_record['version']
                or registration_entry['sha256'] != database_image_record['sha256']):
            raise ValueError('빌보드 불변 이미지 변경 ' + texture_key_name)
        return
    if database_image_record['version'] != billboard_image_version(database_image_record):
        raise ValueError('불변 빌보드 이미지 버전 오류 ' + texture_key_name)
    previous_source_path = asset_repository_root / registration_entry['path']
    if (previous_source_path.resolve() != previous_source_path
            or sha256(previous_source_path.read_bytes()).hexdigest() != registration_entry['sha256']):
        raise ValueError('이전 빌보드 원본 불일치 ' + texture_key_name)
    source_registration_data = registration_entry['source']
    previous_registration_list = list(source_registration_data.get(PREVIOUS_REGISTRATIONS_FIELD, []))
    previous_registration_copy = dict(registration_entry, source={
        field: value for field, value in source_registration_data.items() if field != PREVIOUS_REGISTRATIONS_FIELD})
    previous_registration_list.append(deepcopy(previous_registration_copy))
    registration_entry['source'] = {
        'repository': ASSET_REPOSITORY_NAME, 'operation': '빌보드 이미지 교체',
        'billboardImageVersion': database_image_record['version'],
        'billboardTextureKey': texture_key_name, PREVIOUS_REGISTRATIONS_FIELD: previous_registration_list,
    }
    registration_entry.update({field:database_image_record[field] for field in ('path','sha256','width','height')})


def validate_billboard_consumer(texture_key, image, lock_entries, scenery):
    """카탈로그와 소비자의 논리 키, 원본 경로, 해시가 일대일이어야 한다."""
    logical_path = f'assets/structures/{texture_key}.png'
    source_path = image['path']
    matches = [entry for entry in lock_entries if isinstance(entry, dict)
               and (entry.get('path') == logical_path or entry.get('source_path') == source_path)]
    if (matches != [dict(path=logical_path, source_path=source_path, sha256=image['sha256'])]
            or scenery.get(texture_key.replace('-', '_')) != source_path
            or list(scenery.values()).count(source_path) != 1):
        raise ValueError('빌보드 소비자 잠금 또는 장식 경로 불일치 ' + texture_key)
    return matches[0]


def prepare_billboard_consumers(asset_repository_root, changed_texture_sources, original_file_bytes, pending_file_bytes):
    """잠금의 논리 경로와 장식 키는 유지하고 두 파일을 기존 원장 롤백 범위에 넣는다."""
    frontend_repository_root = asset_repository_root.parent / 'slime-frontend'
    if not changed_texture_sources:
        return set()
    if not frontend_repository_root.is_dir():
        raise ValueError('빌보드 소비자 저장소 누락: ' + str(frontend_repository_root))
    sprite_lock_path = frontend_repository_root / 'sprite-assets.lock.yaml'
    scenery_list_path = frontend_repository_root / 'src/game/terrain/scenery.asset-list.yaml'
    consumer_file_paths = {sprite_lock_path, scenery_list_path}
    for consumer_file_path in consumer_file_paths:
        if consumer_file_path.resolve() != consumer_file_path:
            raise ValueError('빌보드 소비자 경로 이탈')
        if not consumer_file_path.is_file():
            raise ValueError('빌보드 소비자 파일 누락: ' + str(consumer_file_path))
        original_file_bytes.setdefault(consumer_file_path, consumer_file_path.read_bytes())
    sprite_lock_data = yaml.load(pending_file_bytes.get(sprite_lock_path, original_file_bytes[sprite_lock_path]),
                                 Loader=UniqueConfigLoader)
    scenery_list_data = yaml.load(pending_file_bytes.get(scenery_list_path, original_file_bytes[scenery_list_path]),
                                  Loader=UniqueConfigLoader)
    if (not isinstance(sprite_lock_data, dict) or sprite_lock_data.get('repository') != ASSET_REPOSITORY_NAME
            or sprite_lock_data.get('schema_version') != 1 or not isinstance(sprite_lock_data.get('files'), list)
            or not all(isinstance(entry, dict) for entry in sprite_lock_data['files'])
            or not isinstance(scenery_list_data, dict)):
        raise ValueError('빌보드 소비자 잠금 형식 오류')
    for texture_key_name, (previous_image_source, next_image_source) in changed_texture_sources.items():
        scenery_texture_key = texture_key_name.replace('-', '_')
        lock_entry = validate_billboard_consumer(texture_key_name, previous_image_source,
                                                  sprite_lock_data['files'], scenery_list_data)
        if next_image_source is None:
            sprite_lock_data['files'].remove(lock_entry)
            del scenery_list_data[scenery_texture_key]
        else:
            billboard_image_version(next_image_source)
            lock_entry.update(source_path=next_image_source['path'], sha256=next_image_source['sha256'])
            scenery_list_data[scenery_texture_key] = next_image_source['path']
            validate_billboard_consumer(texture_key_name, next_image_source, sprite_lock_data['files'], scenery_list_data)
    for consumer_file_path, consumer_file_data in ((sprite_lock_path,sprite_lock_data),(scenery_list_path,scenery_list_data)):
        pending_file_bytes[consumer_file_path] = yaml.safe_dump(consumer_file_data, allow_unicode=True, sort_keys=False).encode()
    return consumer_file_paths
