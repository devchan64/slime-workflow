"""활성 자료와 소비자 잠금을 읽기 전용으로 대조한다."""
from workflow.common.asset_contract import (
    ASSET_REPOSITORY_NAME, RETIRED_LIFECYCLE_STATUS, SPRITE_LOCK_FILENAME, FRONTEND_REPOSITORY_NAME,
)
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess

import yaml

from workflow.common.actor_ledger import read_asset_bytes
from workflow.domains.map_assets.billboard_versions import billboard_image_version, validate_billboard_consumer
from workflow.maintenance.sync_billboard_catalog import load_billboard_catalog
from workflow.common.asset_registrations import RegistrationLoader, registration_bytes
from workflow.domains.character_animation.sprite_sheet_editor import validate_animation_lock_pair

LEGACY_VERSION = 'v1'
ADOPTED_VERSIONS = ('main', LEGACY_VERSION)
FRONTEND_PREFIX = FRONTEND_REPOSITORY_NAME + '/'
CONSUMER_LOCK_PATHS = (
    FRONTEND_PREFIX + 'map-assets.lock.yaml',
    FRONTEND_PREFIX + 'ui-assets.lock.yaml',
    FRONTEND_PREFIX + SPRITE_LOCK_FILENAME,
    'slime-server/map-data.lock.yaml',
)
# 공급 버전(1.3.9), API 및 스키마 필드는 검사하지 않는다.
ASSET_VERSION_TOKEN = re.compile(r'(?:^|[./_-])(v\d+)(?=$|[./_-])', re.I)


# 숫자로만 된 공급 버전, -source 원본 구분자와 -32 크기 표기는 유지한다.
NONFINAL_SUFFIX = re.compile(
    r'(?:^|[./_-])(?:main|v\d+)(?:\.\d|[._-]?(?:edit(?:ed)?|candidate|test|draft|rev(?:ision)?|r)(?=[\d./_-]|$))', re.I)


def check_asset_path(asset_relative_path):
    if (not isinstance(asset_relative_path, str) or not asset_relative_path.startswith('assets/') or '\\' in asset_relative_path
            or any(segment in ('', '.', '..') for segment in asset_relative_path.split('/'))):
        raise ValueError('자료 경로 이탈 또는 비정규 경로')
    if (re.search(r'(?:^|[./_-])r[0-9]+(?=$|[./_-])', asset_relative_path, re.I)
            or NONFINAL_SUFFIX.search(asset_relative_path)
            or any(version != LEGACY_VERSION for version in ASSET_VERSION_TOKEN.findall(asset_relative_path))):
        raise ValueError('확정 경로에 main·v1 이외 버전 포함')


def check_replaced_billboard(asset_root, entry):
    """커밋 후에도 교체 직전 v1의 경로와 해시를 보관 원본으로 검증한다."""
    source = entry.get('source', {})
    if not ('billboardImageVersion' in source or 'billboardTextureKey' in source
            or source.get('operation') == '빌보드 이미지 교체'):
        return
    history = source.get('previousRegistrations')
    if (source.get('billboardImageVersion') != billboard_image_version(entry)
            or not source.get('billboardTextureKey') or not isinstance(history, list)
            or not history or not isinstance(history[-1], dict)):
        raise ValueError('빌보드 불변 이미지 버전·장식 키 또는 교체 이력 불일치')
    previous = history[-1]
    path = previous.get('path')
    if (not isinstance(path, str) or not path.startswith(('assets/buildings/', 'assets/billboards/'))
            or not path.endswith('.png') or previous.get('version') not in ADOPTED_VERSIONS
            or previous.get('managementId') != entry['managementId']):
        raise ValueError('이전 빌보드 등록 정보 불일치')
    original = asset_root / path
    if (original.resolve() != original or not original.is_file()
            or sha256(original.read_bytes()).hexdigest() != previous.get('sha256')):
        raise ValueError(f'이전 빌보드 원본 SHA-256 불일치 {path}')


def check_active_registrations(asset_repository_root, registration_entries, audit_errors):
    active_registration_index = {}
    for registration_entry in registration_entries:
        if registration_entry.get('source', {}).get('lifecycle_status') == RETIRED_LIFECYCLE_STATUS:
            continue
        registered_source_path = registration_entry['path']
        try:
            check_asset_path(registered_source_path)
            if registered_source_path in active_registration_index:
                raise ValueError('활성 경로 중복')
            active_registration_index[registered_source_path] = registration_entry
            if registration_entry.get('version') not in ADOPTED_VERSIONS:
                audit_errors.append(f"{registered_source_path}: 등록 버전 {registration_entry.get('version')!r}")
            registered_file_path = asset_repository_root / registered_source_path
            if registered_file_path.resolve() != registered_file_path:
                raise ValueError('원본 경로에 링크 포함')
            registered_asset_bytes = read_asset_bytes(registered_file_path, registration_entry['sha256'])
            if sha256(registered_asset_bytes).hexdigest() != registration_entry['sha256']:
                raise ValueError('등록 SHA-256과 원본 불일치')
            check_replaced_billboard(asset_repository_root, registration_entry)
            if registered_source_path.endswith('.animation.json'):
                animation_version_label = json.loads(registered_asset_bytes).get('version')
                if animation_version_label != registration_entry['version'] or animation_version_label not in ADOPTED_VERSIONS:
                    raise ValueError(f'좌표맵 내부 버전 {animation_version_label!r}')
        except (OSError, ValueError, KeyError) as validation_error:
            audit_errors.append(f'{registered_source_path}: {validation_error}')
    if not active_registration_index:
        audit_errors.append('활성 등록 원장 비어 있음')
    return active_registration_index


def matches_billboard_replacement(logical_asset_path, previous_lock, registration_entry):
    """기준 커밋의 잠금과 동일한 과거 등록만 교체 근거로 인정한다."""
    source = registration_entry.get('source', {})
    key = source.get('billboardTextureKey')
    previous_digest = previous_lock.get('sha256')
    management_id = registration_entry.get('managementId')
    history = source.get('previousRegistrations')
    if (not previous_lock.get('source_path') or not key or logical_asset_path != f'assets/structures/{key}.png'
            or not management_id or registration_entry.get('version') not in ADOPTED_VERSIONS
            or not isinstance(previous_digest, str) or not re.fullmatch('[0-9a-f]{64}', previous_digest)
            or previous_lock.get('version', registration_entry['version']) != registration_entry['version'] or not isinstance(history, list)):
        return False
    if source.get('billboardImageVersion') != billboard_image_version(registration_entry):
        return False
    return any(isinstance(row, dict) and row.get('path') == previous_lock['source_path']
               and row.get('version') == registration_entry['version'] and row.get('managementId') == management_id
               and row.get('sha256') == previous_digest for row in history)


def check_billboard_catalog(catalog, sprite_lock, scenery, registrations, audit_errors):
    if not isinstance(sprite_lock, dict) or not isinstance(sprite_lock.get('files'), list):
        audit_errors.append('빌보드 소비자 잠금 형식 오류')
        return
    if not isinstance(scenery, dict) or not all(isinstance(value, str) for value in scenery.values()):
        audit_errors.append('빌보드 장식 목록 형식 오류')
        return
    expected_paths = set()
    for item in catalog['billboards']:
        key = item['texture_key']
        image = item['source_file']
        expected_paths.add(image['path'])
        try:
            registration = registrations.get(image['path'])
            if (not registration or registration['managementId'] != item['asset_ref']['management_id']
                    or registration['version'] != item['asset_ref']['version']
                    or registration['sha256'] != image['sha256']):
                raise ValueError('카탈로그와 활성 등록 불일치')
            # 해시 경로로 최초 적재한 v1은 DB 교체 키가 없다. 경로만으로 교체를 추정하지 않는다.
            source = registration['source']
            if image['path'].startswith('assets/billboards/versions/'):
                billboard_image_version(image)
            if 'billboardImageVersion' in source and source.get('billboardTextureKey') != key:
                raise ValueError('빌보드 교체 장식 키 불일치')
            validate_billboard_consumer(key, image, sprite_lock['files'], scenery)
        except (KeyError, ValueError) as error:
            audit_errors.append(f'빌보드 {key}: {error}')
    consumer_paths = {entry['source_path'] for entry in sprite_lock['files']
                      if isinstance(entry, dict) and isinstance(entry.get('source_path'), str)}
    for path in sorted(set(scenery.values()) | consumer_paths):
        if path.startswith('assets/billboards/') and path not in expected_paths:
            audit_errors.append(f'빌보드 카탈로그에 없는 소비자 참조 {path}')


def check_consumer_lock(lock_relative_path, current_lock_data, baseline_lock_data,
                        active_registration_index, audit_errors):
    if (not isinstance(current_lock_data, dict) or current_lock_data.get('repository') != ASSET_REPOSITORY_NAME
            or not isinstance(current_lock_data.get('files'), list) or not current_lock_data['files']):
        audit_errors.append(f'{lock_relative_path}: 저장소 또는 파일 목록 오류')
        return
    # 지형 별칭 등 원본 이름만으로 계산할 수 없는 논리 경로는 소비자 기준 커밋과 대조한다.
    baseline_path_index = {item['path']: item for item in baseline_lock_data['files']}
    if len(baseline_path_index) != len(baseline_lock_data['files']):
        audit_errors.append(f'{lock_relative_path}: 기준 잠금 논리 경로 중복')
    seen_logical_paths = set()
    current_lock_entries = current_lock_data['files']
    for lock_entry_number, lock_file_entry in enumerate(current_lock_entries, 1):
        if not isinstance(lock_file_entry, dict) or not isinstance(lock_file_entry.get('path'), str):
            audit_errors.append(f'{lock_relative_path}: files[{lock_entry_number}] 논리 경로 누락')
            continue
        logical_asset_path = lock_file_entry['path']
        try:
            check_asset_path(logical_asset_path)
            if logical_asset_path in seen_logical_paths:
                raise ValueError('논리 경로 중복')
            seen_logical_paths.add(logical_asset_path)
            if lock_relative_path.startswith(FRONTEND_PREFIX) and 'source_path' not in lock_file_entry:
                raise ValueError('원본 경로 누락')
            registered_source_path = lock_file_entry.get('source_path', logical_asset_path)
            check_asset_path(registered_source_path)
            previous_lock = baseline_path_index.get(logical_asset_path, {})
            previous_source_path = previous_lock.get('source_path', previous_lock.get('path'))
            if (previous_source_path != registered_source_path
                    and not (lock_relative_path.endswith(SPRITE_LOCK_FILENAME) and previous_source_path
                             and matches_billboard_replacement(logical_asset_path, previous_lock,
                                                              active_registration_index.get(registered_source_path, {})))):
                audit_errors.append(f'{lock_relative_path}: {logical_asset_path} → {registered_source_path} 경로 변경')
            if registered_source_path not in active_registration_index:
                raise ValueError(f'활성 등록 누락 {registered_source_path}')
            registration_entry = active_registration_index[registered_source_path]
            if lock_file_entry.get('version', registration_entry['version']) != registration_entry['version']:
                raise ValueError('등록 버전 불일치')
            if lock_file_entry.get('sha256') != registration_entry['sha256']:
                raise ValueError(f'잠금 SHA-256 불일치 {registered_source_path}')
        except (ValueError, KeyError) as validation_error:
            audit_errors.append(f'{lock_relative_path}: {logical_asset_path}: {validation_error}')
    for missing_asset_path in sorted(baseline_path_index.keys() - seen_logical_paths):
        audit_errors.append(f'{lock_relative_path}: 논리 경로 누락 {missing_asset_path}')
    if lock_relative_path.endswith(SPRITE_LOCK_FILENAME):
        for metadata_source_path in active_registration_index:
            if metadata_source_path.endswith('.animation.json'):
                try:
                    validate_animation_lock_pair(current_lock_entries, metadata_source_path)
                except (ValueError, KeyError, TypeError) as validation_error:
                    audit_errors.append(f'{lock_relative_path}: {metadata_source_path}: {validation_error}')


def audit_workspace_versions(workspace_root_path, report_audit_step):
    asset_repository_root = workspace_root_path / ASSET_REPOSITORY_NAME
    ledger_manifest_path = asset_repository_root / 'ledger/manifest.yaml'
    initial_manifest_bytes = ledger_manifest_path.read_bytes()
    registration_entries = yaml.load(registration_bytes(asset_repository_root), Loader=RegistrationLoader)['assets']
    audit_errors = []
    active_registration_index = check_active_registrations(asset_repository_root, registration_entries, audit_errors)
    report_audit_step(f'활성 {len(active_registration_index)} / 전체 {len(registration_entries)}')
    for lock_relative_path in CONSUMER_LOCK_PATHS:
        consumer_lock_path = workspace_root_path / lock_relative_path
        if not consumer_lock_path.is_file() or consumer_lock_path.resolve() != consumer_lock_path:
            audit_errors.append(f'{lock_relative_path}: 소비자 잠금 누락 또는 경로 이탈')
            continue
        baseline_variable_name = ('SLIME_FRONTEND_BASE' if consumer_lock_path.parent.name == FRONTEND_REPOSITORY_NAME
                                  else 'SLIME_PRIVATE_BASE')
        baseline_commit_hash = subprocess.check_output(
            ['git', 'rev-parse', '--verify', '--end-of-options',
             os.environ.get(baseline_variable_name, 'HEAD') + '^{commit}'],
            cwd=consumer_lock_path.parent, text=True).strip()
        baseline_lock_bytes = subprocess.check_output(
            ['git', 'show', f'{baseline_commit_hash}:{consumer_lock_path.name}'], cwd=consumer_lock_path.parent)
        current_lock_data = yaml.load(consumer_lock_path.read_bytes(), Loader=RegistrationLoader)
        check_consumer_lock(lock_relative_path, current_lock_data,
                            yaml.load(baseline_lock_bytes, Loader=RegistrationLoader),
                            active_registration_index, audit_errors)
        if lock_relative_path.endswith(SPRITE_LOCK_FILENAME):
            scenery_path = consumer_lock_path.parent / 'src/game/terrain/scenery.asset-list.yaml'
            if not scenery_path.is_file() or scenery_path.resolve() != scenery_path:
                audit_errors.append(f'{scenery_path}: 장식 목록 누락 또는 경로 이탈')
            else:
                catalog = load_billboard_catalog(asset_repository_root)
                scenery = yaml.load(scenery_path.read_bytes(), Loader=RegistrationLoader)
                check_billboard_catalog(catalog, current_lock_data, scenery, active_registration_index, audit_errors)
                report_audit_step(f"빌보드 소비자 {len(catalog['billboards'])}건")
        if isinstance(current_lock_data, dict) and isinstance(current_lock_data.get('files'), list):
            report_audit_step(f"{lock_relative_path} 기준 {baseline_commit_hash[:12]} {len(current_lock_data['files'])}건")
    report_audit_step(f'좌표맵 {sum(path.endswith(".animation.json") for path in active_registration_index)}쌍 / 오류 {len(audit_errors)}건')
    if ledger_manifest_path.read_bytes() != initial_manifest_bytes:
        audit_errors.append('검사 중 원장 변경')
    return audit_errors


if __name__ == '__main__':
    import sys

    workspace_audit_errors = audit_workspace_versions(Path(__file__).resolve().parents[3], print)
    for workspace_audit_error in workspace_audit_errors:
        print(workspace_audit_error, file=sys.stderr)
    raise SystemExit(int(bool(workspace_audit_errors)))
