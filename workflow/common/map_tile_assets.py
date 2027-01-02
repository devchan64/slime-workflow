"""에셋 저장소에서 등록된 맵 타일 원본과 출처를 검증한다."""
from workflow.common.asset_contract import ASSET_ROOT_VARIABLE, ASSET_REPOSITORY_NAME, RETIRED_LIFECYCLE_STATUS
from workflow.common.asset_registrations import RegistrationEdit, registration_catalog
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from functools import lru_cache
from threading import Lock
import hashlib
import json
from workflow.common.actor_ledger import read_asset_bytes
import os
import re
from pathlib import Path

import yaml

DEFAULT_ASSET_REPOSITORY = Path(__file__).resolve().parents[3] / ASSET_REPOSITORY_NAME


class UniqueAssetYamlLoader(getattr(yaml, 'CSafeLoader', yaml.SafeLoader)):
    """등록부의 중복 키를 거절한다."""


def construct_unique_mapping(current_yaml_loader, current_mapping_node, deep=False):
    current_mapping_values = {}
    for current_key_node, current_value_node in current_mapping_node.value:
        current_key_value = current_yaml_loader.construct_object(current_key_node, deep=deep)
        if current_key_value in current_mapping_values:
            raise ValueError(f'에셋 등록부 중복 키: {current_key_value}')
        current_mapping_values[current_key_value] = current_yaml_loader.construct_object(current_value_node, deep=deep)
    return current_mapping_values


UniqueAssetYamlLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_unique_mapping)


_registry_snapshot = ContextVar('map_registry_snapshot', default=None)


@contextmanager
def registry_read_scope():
    # 조회 범위에서는 검증된 등록부의 사본을 재사용할 수 있다.
    if _registry_snapshot.get() is not None:
        yield
        return
    token = _registry_snapshot.set(())
    try:
        yield
    finally:
        _registry_snapshot.reset(token)


def load_registered_tiles(asset_repository_path=None, *, only_path=None, folder_prefix=None):
    """이미지 한 장 요청은 해당 행만 복사한다. 원문 갱신과 해시 대조는 전체 조회와 같다."""
    root, records = _registry_records(asset_repository_path)
    if folder_prefix is not None:
        if only_path is not None or not folder_prefix.endswith('/'):
            raise ValueError('등록 폴더와 개별 경로를 구분하세요.')
        return root, {path: deepcopy(record) for path, record in records.items() if path.startswith(folder_prefix)}
    if only_path is not None:
        return root, {only_path: deepcopy(records[only_path])} if only_path in records else {}
    return root, deepcopy(records) if _registry_snapshot.get() is not None else records


def resolve_registry_root(asset_repository_path=None):
    return Path(asset_repository_path or os.environ.get(ASSET_ROOT_VARIABLE, DEFAULT_ASSET_REPOSITORY)).resolve()


def _registry_records(asset_repository_path):
    asset_repository_path = resolve_registry_root(asset_repository_path)
    # Always reopen the registry. A timestamp or size cannot detect all replacements.
    registry = RegistrationEdit.open(asset_repository_path)
    snapshot = _registry_snapshot.get()
    if snapshot is not None and isinstance(registry, RegistrationEdit):
        source, _ = registration_catalog(asset_repository_path)
    else:
        source = registry.read_text()
    if snapshot and snapshot[:2] == (asset_repository_path, source):
        return asset_repository_path, snapshot[2]
    if snapshot is None:
        return asset_repository_path, _parse_registered_tiles(source)
    # 병렬 이미지 요청이 같은 원문을 동시에 파싱하지 않도록 한다.
    with _registry_parse_lock:
        records = _cached_registered_tiles(source)
    _registry_snapshot.set((asset_repository_path, source, records))
    return asset_repository_path, records


_registry_parse_lock = Lock()


@lru_cache(maxsize=1)
def _cached_registered_tiles(source):
    """전체 원문이 같은 경우에만 파싱 결과를 공유한다. 반환한 원본은 외부로 노출하지 않는다."""
    return _parse_registered_tiles(source)


def _parse_registered_tiles(source):
    # 등록 서비스의 불변 JSON 바이트와 외부 YAML 문서를 구분하고 행 검증은 공유한다.
    asset_registry_record = (json.loads(source) if isinstance(source, bytes)
                             else yaml.load(source, Loader=UniqueAssetYamlLoader))
    if not isinstance(asset_registry_record, dict) or set(asset_registry_record) != {'schema_version', 'assets'} or type(asset_registry_record['schema_version']) is not int or asset_registry_record['schema_version'] != 1 or not isinstance(asset_registry_record['assets'], list):
        raise ValueError('에셋 등록부 형식 오류')
    registered_tile_records = {}
    registered_version_pairs = set()
    required_asset_fields = {'managementId', 'version', 'path', 'sha256', 'source'}
    optional_asset_fields = {'frontend_path', 'name', 'width', 'height', 'license'}
    for current_asset_record in asset_registry_record['assets']:
        if not isinstance(current_asset_record, dict) or not required_asset_fields <= current_asset_record.keys() or current_asset_record.keys() - required_asset_fields - optional_asset_fields:
            raise ValueError('에셋 등록 항목 필드 오류')
        if any(not isinstance(current_asset_record[current_field_name], str) or not current_asset_record[current_field_name] for current_field_name in ('managementId', 'version', 'path', 'sha256')) or not isinstance(current_asset_record['source'], dict):
            raise ValueError('에셋 등록 항목 자료형 오류')
        current_version_pair = (current_asset_record['managementId'], current_asset_record['version'])
        if current_version_pair in registered_version_pairs or current_asset_record['path'] in registered_tile_records:
            raise ValueError('에셋 ID·버전 또는 경로 중복')
        registered_version_pairs.add(current_version_pair)
        registered_tile_records[current_asset_record['path']] = current_asset_record
    return registered_tile_records


def validate_registered_tile_inventory(asset_repository_path=None, registered_tile_records=None):
    """타일 원본·등록부·해시가 한 단위로 유지되는지 기동 전에 검증한다."""
    if asset_repository_path is None or registered_tile_records is None:
        asset_repository_path, registered_tile_records = load_registered_tiles()
    tile_root_directory = asset_repository_path / 'assets/tiles'
    if not tile_root_directory.is_dir():
        raise ValueError('맵 타일 원본 디렉터리가 없습니다.')
    source_tile_paths = {
        current_tile_path.relative_to(asset_repository_path).as_posix()
        for current_tile_path in tile_root_directory.rglob('*')
        if current_tile_path.is_file() and current_tile_path.name != '.gitkeep'
    }
    registered_tile_paths = {
        current_asset_path
        for current_asset_path in registered_tile_records
        if current_asset_path.startswith('assets/tiles/')
    }
    unregistered_tile_paths = sorted(source_tile_paths - registered_tile_paths)
    if unregistered_tile_paths:
        raise ValueError('미등록 맵 타일 원본: '+', '.join(unregistered_tile_paths))
    missing_tile_paths = sorted(registered_tile_paths - source_tile_paths)
    if missing_tile_paths:
        raise ValueError('등록된 맵 타일 원본 누락: '+', '.join(missing_tile_paths))
    for current_asset_path in sorted(registered_tile_paths):
        resolve_registered_asset(current_asset_path, asset_repository_path, registered_tile_records, 'assets/tiles')


def resolve_registered_asset(asset_relative_path, asset_repository_path, registered_tile_records, asset_directory_prefix):
    if not isinstance(asset_relative_path, str) or not asset_relative_path.startswith(asset_directory_prefix+'/') or '..' in Path(asset_relative_path).parts:
        raise ValueError(f'맵 타일 원본 경로 오류: {asset_relative_path}')
    if asset_relative_path not in registered_tile_records:
        raise ValueError(f'미등록 맵 타일: {asset_relative_path}')
    current_asset_record = registered_tile_records[asset_relative_path]
    source_texture_path = (asset_repository_path / asset_relative_path).resolve()
    if not source_texture_path.is_relative_to(asset_repository_path / asset_directory_prefix):
        raise ValueError('맵 타일 원본이 에셋 경로 밖에 있습니다.')
    current_asset_digest = hashlib.sha256(read_asset_bytes(source_texture_path,current_asset_record['sha256'])).hexdigest()
    if current_asset_digest != current_asset_record['sha256']:
        # 크롭·속성 저장 중 앞서 읽은 등록부가 낡아진 경우 최신 등록 해시로 다시 검증한다.
        # 등록부가 그대로인 실제 파일 손상은 계속 거절한다.
        _, current_latest_records = load_registered_tiles(asset_repository_path)
        current_latest_record = current_latest_records.get(asset_relative_path)
        if current_latest_record is not None and current_latest_record['sha256'] != current_asset_record['sha256']:
            current_asset_record = current_latest_record
            current_asset_digest = hashlib.sha256(read_asset_bytes(source_texture_path,current_asset_record['sha256'])).hexdigest()
            registered_tile_records.update(current_latest_records)
        if current_asset_digest != current_asset_record['sha256']:
            raise ValueError(f'맵 타일 원본 해시 불일치: {asset_relative_path}')
    return source_texture_path, {'repository': ASSET_REPOSITORY_NAME, 'source': asset_relative_path, 'managementId': current_asset_record['managementId'], 'version': current_asset_record['version'], 'sha256': current_asset_digest}


def resolve_registered_tile(asset_relative_path, asset_repository_path, registered_tile_records):
    current_asset_record = registered_tile_records.get(asset_relative_path)
    if current_asset_record is not None and current_asset_record.get('source', {}).get('lifecycle_status') == RETIRED_LIFECYCLE_STATUS:
        raise ValueError(f'폐기된 맵 타일: {asset_relative_path}')
    return resolve_registered_asset(asset_relative_path, asset_repository_path, registered_tile_records, 'assets/tiles')


def resolve_registered_sprite(asset_relative_path, current_source_catalog=None):
    asset_repository_path, registered_asset_records = load_registered_tiles() if current_source_catalog is None else current_source_catalog
    sprite_directory_prefix = select_sprite_source_prefix(asset_relative_path)
    return resolve_registered_asset(asset_relative_path, asset_repository_path, registered_asset_records, sprite_directory_prefix)


def select_sprite_source_prefix(asset_relative_path):
    """캐릭터 분류와 몬스터·구조물의 허용 경로를 구분한다."""
    if not isinstance(asset_relative_path, str) or '..' in Path(asset_relative_path).parts:
        raise ValueError('스프라이트 원본 경로 오류')
    if re.fullmatch(r'assets/buildings/[\w-]+\.png', asset_relative_path):
        return 'assets/buildings'
    if re.fullmatch(r'assets/billboards/versions/[0-9a-f]{64}\.png', asset_relative_path):
        return 'assets/billboards'
    if re.fullmatch(r'assets/billboards/[\w-]+\.(png|animation\.json)', asset_relative_path):
        return 'assets/billboards'
    if re.fullmatch(r'assets/characters/[\w-]+/(animations|emotion-cutins)/[\w./-]+', asset_relative_path):
        return 'assets/characters'
    if re.fullmatch(r'assets/sprites/(effects|monsters|structures)/[\w./-]+', asset_relative_path):
        return 'assets/sprites'
    raise ValueError(f'스프라이트 원본 경로 오류: {asset_relative_path}')
