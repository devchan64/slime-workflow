"""활성 자료와 소비자 잠금을 읽기 전용으로 대조한다."""
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess

import yaml

from workflow.common.actor_ledger import read_asset_bytes
from workflow.common.asset_registrations import RegistrationLoader, registration_bytes
from workflow.domains.character_animation.sprite_sheet_editor import validate_animation_lock_pair

CONSUMER_LOCK_PATHS = (
    'slime-frontend/map-assets.lock.yaml',
    'slime-frontend/ui-assets.lock.yaml',
    'slime-frontend/sprite-assets.lock.yaml',
    'slime-server-private/map-data.lock.yaml',
)
# 공급 버전(1.3.9), API 및 스키마 필드는 검사하지 않는다.
ASSET_VERSION_TOKEN = re.compile(r'(?:^|[./_-])(v\d+(?:-r\d*)?)(?=$|[./_-])', re.I)


def check_asset_path(asset_relative_path):
    if (not isinstance(asset_relative_path, str) or not asset_relative_path.startswith('assets/') or '\\' in asset_relative_path
            or any(segment in ('', '.', '..') for segment in asset_relative_path.split('/'))):
        raise ValueError('자료 경로 이탈 또는 비정규 경로')
    if any(version != 'v1' for version in ASSET_VERSION_TOKEN.findall(asset_relative_path)):
        raise ValueError('확정 경로에 v1 이외 버전 포함')


def check_active_registrations(asset_repository_root, registration_entries, audit_errors):
    active_registration_index = {}
    for registration_entry in registration_entries:
        if registration_entry.get('source', {}).get('lifecycle_status') == 'retired':
            continue
        registered_source_path = registration_entry['path']
        try:
            check_asset_path(registered_source_path)
            if registered_source_path in active_registration_index:
                raise ValueError('활성 경로 중복')
            active_registration_index[registered_source_path] = registration_entry
            if registration_entry.get('version') != 'v1':
                audit_errors.append(f"{registered_source_path}: 등록 버전 {registration_entry.get('version')!r}")
            registered_file_path = asset_repository_root / registered_source_path
            if registered_file_path.resolve() != registered_file_path:
                raise ValueError('원본 경로에 링크 포함')
            registered_asset_bytes = read_asset_bytes(registered_file_path, registration_entry['sha256'])
            if sha256(registered_asset_bytes).hexdigest() != registration_entry['sha256']:
                raise ValueError('등록 SHA-256과 원본 불일치')
            if registered_source_path.endswith('.animation.json'):
                animation_version_label = json.loads(registered_asset_bytes).get('version')
                if animation_version_label != 'v1':
                    raise ValueError(f'좌표맵 내부 버전 {animation_version_label!r}')
        except (OSError, ValueError, KeyError) as validation_error:
            audit_errors.append(f'{registered_source_path}: {validation_error}')
    if not active_registration_index:
        audit_errors.append('활성 등록 원장 비어 있음')
    return active_registration_index


def matches_billboard_replacement(logical_asset_path, previous_source_path, registration_entry):
    """같은 논리 키의 이전 등록과 새 불변 이미지가 모두 확인될 때만 경로 전환을 허용한다."""
    source_registration_data = registration_entry.get('source', {})
    billboard_texture_key = source_registration_data.get('billboardTextureKey')
    return (billboard_texture_key and logical_asset_path == f'assets/structures/{billboard_texture_key}.png'
            and registration_entry['version'] == 'v1'
            and registration_entry['path'] == 'assets/billboards/versions/' + registration_entry['sha256'] + '.png'
            and source_registration_data.get('billboardImageVersion') == 'source-sha256-' + registration_entry['sha256']
            and any(row['path'] == previous_source_path and row['version'] == 'v1'
                    and row['managementId'] == registration_entry['managementId']
                    for row in source_registration_data.get('previousRegistrations', [])))


def check_consumer_lock(lock_relative_path, current_lock_data, baseline_lock_data,
                        active_registration_index, audit_errors):
    if current_lock_data.get('repository') != 'slime-assets' or not current_lock_data.get('files'):
        audit_errors.append(f'{lock_relative_path}: 저장소 또는 파일 목록 오류')
        return
    # 지형 별칭 등 원본 이름만으로 계산할 수 없는 논리 경로는 소비자 기준 커밋과 대조한다.
    baseline_path_index = {item['path']: item.get('source_path', item['path'])
                           for item in baseline_lock_data['files']}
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
            if lock_relative_path.startswith('slime-frontend/') and 'source_path' not in lock_file_entry:
                raise ValueError('원본 경로 누락')
            registered_source_path = lock_file_entry.get('source_path', logical_asset_path)
            check_asset_path(registered_source_path)
            previous_source_path = baseline_path_index.get(logical_asset_path)
            if (previous_source_path != registered_source_path
                    and not (lock_relative_path.endswith('sprite-assets.lock.yaml') and previous_source_path
                             and matches_billboard_replacement(logical_asset_path, previous_source_path,
                                                              active_registration_index.get(registered_source_path, {})))):
                audit_errors.append(f'{lock_relative_path}: {logical_asset_path} → {registered_source_path} 경로 변경')
            if registered_source_path not in active_registration_index:
                raise ValueError(f'활성 등록 누락 {registered_source_path}')
            registration_entry = active_registration_index[registered_source_path]
            if lock_file_entry.get('version', 'v1') != registration_entry['version']:
                raise ValueError('등록 버전 불일치')
            if lock_file_entry.get('sha256') != registration_entry['sha256']:
                raise ValueError(f'잠금 SHA-256 불일치 {registered_source_path}')
        except (ValueError, KeyError) as validation_error:
            audit_errors.append(f'{lock_relative_path}: {logical_asset_path}: {validation_error}')
    for missing_asset_path in sorted(baseline_path_index.keys() - seen_logical_paths):
        audit_errors.append(f'{lock_relative_path}: 논리 경로 누락 {missing_asset_path}')
    if lock_relative_path.endswith('sprite-assets.lock.yaml'):
        for metadata_source_path in active_registration_index:
            if metadata_source_path.endswith('.animation.json'):
                try:
                    validate_animation_lock_pair(current_lock_entries, metadata_source_path)
                except (ValueError, KeyError, TypeError) as validation_error:
                    audit_errors.append(f'{lock_relative_path}: {metadata_source_path}: {validation_error}')


def audit_workspace_versions(workspace_root_path, report_audit_step):
    asset_repository_root = workspace_root_path / 'slime-assets'
    ledger_manifest_path = asset_repository_root / 'ledger/manifest.yaml'
    initial_manifest_bytes = ledger_manifest_path.read_bytes()
    registration_entries = yaml.load(registration_bytes(asset_repository_root), Loader=RegistrationLoader)['assets']
    audit_errors = []
    active_registration_index = check_active_registrations(asset_repository_root, registration_entries, audit_errors)
    report_audit_step(f'활성 {len(active_registration_index)} / 전체 {len(registration_entries)}')
    for lock_relative_path in CONSUMER_LOCK_PATHS:
        consumer_lock_path = workspace_root_path / lock_relative_path
        baseline_variable_name = ('SLIME_FRONTEND_BASE' if consumer_lock_path.parent.name == 'slime-frontend'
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
        report_audit_step(f"{lock_relative_path} 기준 {baseline_commit_hash[:12]} {len(current_lock_data.get('files', []))}건")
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
