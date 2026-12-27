"""명시적으로 전달한 게임 UI 검수 빌드를 검증하고 독립 사본으로 가져온다."""
from workflow.common.ui_bundle_contract import (
    BUNDLE_KIND,
    MANIFEST_FILENAME,
)
from workflow.common.static_review_registry import retired_design_review
from gui.ui_assets import resolve_review_ui_asset, read_review_shared_styles
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

TERRAIN_LAYOUT_PAGE = 'terrain-layout'
TERRAIN_LAYOUT_TEMPLATE = 'terrain-layout.html'
TERRAIN_LAYOUT_PATH = 'review/terrain-layout-manager.html'

BUNDLE_ALLOWED_SUFFIXES = {'.html', '.js', '.css', '.png', '.jpg', '.jpeg', '.webp', '.gif', '.json', '.svg', '.woff', '.woff2'}


def reject_manifest_duplicates(current_field_pairs):
    parsed_manifest_object = {}
    for current_field_name, current_field_value in current_field_pairs:
        if current_field_name in parsed_manifest_object:
            raise ValueError(f'검수 manifest 중복 필드: {current_field_name}')
        parsed_manifest_object[current_field_name] = current_field_value
    return parsed_manifest_object


def validate_bundle_path(current_relative_path):
    if not isinstance(current_relative_path, str) or not current_relative_path or '\\' in current_relative_path:
        raise ValueError('검수 파일 경로 형식 오류')
    parsed_relative_path = PurePosixPath(current_relative_path)
    if parsed_relative_path.is_absolute() or any(current_path_part.startswith('.') for current_path_part in parsed_relative_path.parts) or str(parsed_relative_path) != current_relative_path or parsed_relative_path.suffix not in BUNDLE_ALLOWED_SUFFIXES:
        raise ValueError(f'허용되지 않는 검수 경로: {current_relative_path}')
    return parsed_relative_path


def load_ui_bundle(source_bundle_directory):
    source_bundle_directory = Path(source_bundle_directory).resolve()
    manifest_source_bytes = (source_bundle_directory/MANIFEST_FILENAME).read_bytes()
    bundle_manifest_data = json.loads(manifest_source_bytes, object_pairs_hook=reject_manifest_duplicates)
    expected_manifest_fields = {'schemaVersion', 'kind', 'sourceCommit', 'sourceDirty', 'createdAt', 'pages', 'files'}
    if isinstance(bundle_manifest_data, dict) and bundle_manifest_data.get('schemaVersion') == 2:
        expected_manifest_fields.add('componentModules')
    if not isinstance(bundle_manifest_data, dict) or set(bundle_manifest_data) != expected_manifest_fields or type(bundle_manifest_data['schemaVersion']) is not int or bundle_manifest_data['schemaVersion'] not in (1, 2) or bundle_manifest_data['kind'] != BUNDLE_KIND:
        raise ValueError('지원하지 않는 UI 검수 manifest')
    if not isinstance(bundle_manifest_data['sourceCommit'], str) or not re.fullmatch('[a-f0-9]{40}', bundle_manifest_data['sourceCommit']) or type(bundle_manifest_data['sourceDirty']) is not bool or not isinstance(bundle_manifest_data['createdAt'], str):
        raise ValueError('검수 출처 형식 오류')
    if not isinstance(bundle_manifest_data['files'], list) or not bundle_manifest_data['files'] or not isinstance(bundle_manifest_data['pages'], list) or not bundle_manifest_data['pages']:
        raise ValueError('검수 파일 또는 페이지 목록 누락')
    validated_bundle_files = {}
    for current_file_record in bundle_manifest_data['files']:
        if not isinstance(current_file_record, dict) or set(current_file_record) != {'path', 'sha256'}:
            raise ValueError('검수 파일 항목 형식 오류')
        current_relative_path = current_file_record['path']
        validate_bundle_path(current_relative_path)
        current_source_path = source_bundle_directory/current_relative_path
        if current_relative_path in validated_bundle_files or not current_source_path.resolve().is_relative_to(source_bundle_directory) or any(current_parent_path.is_symlink() for current_parent_path in (current_source_path, *current_source_path.parents)):
            raise ValueError(f'중복 파일 또는 심볼릭 링크: {current_relative_path}')
        current_source_bytes = current_source_path.read_bytes()
        if hashlib.sha256(current_source_bytes).hexdigest() != current_file_record['sha256']:
            raise ValueError(f'검수 파일 해시 불일치: {current_relative_path}')
        validated_bundle_files[current_relative_path] = current_source_bytes
    registered_page_identifiers = set()
    for current_page_record in bundle_manifest_data['pages']:
        if not isinstance(current_page_record, dict) or set(current_page_record) != {'id', 'label', 'path'} or any(not isinstance(current_page_record[current_field_name], str) or not current_page_record[current_field_name].strip() for current_field_name in ('id', 'label', 'path')):
            raise ValueError('검수 페이지 형식 오류')
        if not re.fullmatch('[a-z][a-z0-9-]+', current_page_record['id']) or current_page_record['id'] in registered_page_identifiers:
            raise ValueError('검수 페이지 ID 중복 또는 형식 오류')
        parsed_page_location = urlsplit(current_page_record['path'])
        # 직접 마운트하는 화면은 관리도구의 논리 경로와 검증된 JS 모듈로 연결한다.
        native_modules = bundle_manifest_data.get('componentModules')
        native_page = isinstance(native_modules, dict) and current_page_record['id'] in native_modules
        validate_bundle_path(parsed_page_location.path)
        if (parsed_page_location.scheme or parsed_page_location.netloc or parsed_page_location.fragment
                or not parsed_page_location.path.endswith('.html')
                or (not native_page and parsed_page_location.path not in validated_bundle_files)):
            raise ValueError('검수 진입 경로 누락 또는 외부 주소')
        registered_page_identifiers.add(current_page_record['id'])
    if bundle_manifest_data['schemaVersion'] == 2:
        current_component_modules = bundle_manifest_data['componentModules']
        if not isinstance(current_component_modules, dict) or not current_component_modules:
            raise ValueError('검수 컴포넌트 목록 누락 또는 형식 오류')
        for current_page_identifier, current_module_path in current_component_modules.items():
            if current_page_identifier not in registered_page_identifiers:
                raise ValueError('검수 컴포넌트의 페이지가 등록되지 않았습니다.')
            validate_bundle_path(current_module_path)
            if not current_module_path.endswith('.js') or current_module_path not in validated_bundle_files:
                raise ValueError('검수 컴포넌트 모듈 누락 또는 형식 오류')
    return bundle_manifest_data, validated_bundle_files, manifest_source_bytes


def import_ui_bundle(source_bundle_directory, output_review_directory, emit_review_trace):
    bundle_manifest_data, validated_bundle_files, manifest_source_bytes = load_ui_bundle(source_bundle_directory)
    bundle_content_digest = hashlib.sha256(manifest_source_bytes).hexdigest()
    destination_bundle_name = 'ui-'+bundle_content_digest[:16]
    destination_bundle_root = output_review_directory/destination_bundle_name
    destination_bundle_root.mkdir(exist_ok=False)
    for current_relative_path, current_source_bytes in validated_bundle_files.items():
        destination_file_path = destination_bundle_root/current_relative_path
        destination_file_path.parent.mkdir(parents=True, exist_ok=True)
        destination_file_path.write_bytes(current_source_bytes)
    (destination_bundle_root/MANIFEST_FILENAME).write_bytes(manifest_source_bytes)
    if any(current_page_record['id'] == TERRAIN_LAYOUT_PAGE for current_page_record in bundle_manifest_data['pages']):
        manager_layout_template = resolve_review_ui_asset(TERRAIN_LAYOUT_TEMPLATE).read_text()
        (destination_bundle_root / TERRAIN_LAYOUT_PATH).write_text(manager_layout_template.replace('__SHARED_REVIEW_STYLES__', read_review_shared_styles()))
    emit_review_trace('ui-bundle', f'{destination_bundle_name} files={len(validated_bundle_files)} commit={bundle_manifest_data["sourceCommit"]}')
    source_state = "로컬 수정 포함" if bundle_manifest_data["sourceDirty"] else "커밋 원본"
    description = (
        f'React · {bundle_manifest_data["sourceCommit"]} · {source_state} · '
        f'{bundle_manifest_data["createdAt"]} · {bundle_content_digest}'
    )
    pages = []
    for page in bundle_manifest_data['pages']:
        if retired_design_review(page["id"], page["path"]):
            continue
        relative_path = TERRAIN_LAYOUT_PATH if page['id'] == TERRAIN_LAYOUT_PAGE else page['path']
        pages.append({
            'id': destination_bundle_name + '-' + page['id'],
            'label': page['label'],
            'path': destination_bundle_name + '/' + relative_path,
            'category': 'game-ui',
            'anchorEditor': False,
            'uiMode': 'static',
            'description': description,
        })
    return pages
