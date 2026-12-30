"""프론트엔드 에셋 계약을 읽어 독립적인 애니메이션 검수 스냅샷을 만든다."""
import sys
import os
import re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from workflow.common.review_publication import checked_publication, publication_read, verify_publication
from workflow.common.review_snapshot import SOURCE_GENERATION, source_frontend
from workflow.common.review_service import UI_ONLY, SOURCE, ENTRY
from workflow.common.ui_bundle_cache import retain_review_bundle
from workflow.common.ui_bundle_contract import BUNDLE_DIRECTORY
from workflow.common.animation_labels import CHARACTER_NAMESPACE, add_character_labels, find_animation_label
from workflow.common.game_render_metrics import load_game_render_metrics
from workflow.common.sprite_asset_sources import load_review_sprite_sources
from workflow.common.actor_ledger import read_actor_source, read_asset_bytes
from gui.ui_assets import resolve_review_ui_asset, read_review_shared_styles, read_animation_anchor_template
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import math
import fcntl
import tempfile
import shutil
import threading
import traceback
import subprocess
from workflow.common.asset_contract import ASSET_ROOT_VARIABLE
from workflow.common.map_consumer_lock import resolve_map_consumer_lock
from workflow.common.map_tile_assets import DEFAULT_ASSET_REPOSITORY
from workflow.domains.map_assets.source_contract import MAP_SOURCES_MATCHED
import yaml
try:
    from .link_review_file import link_or_copy_review_file
except ImportError:
    from link_review_file import link_or_copy_review_file

UI_DIRECTORY = re.compile(r'ui-[a-f0-9]{16}')
PUBLICATION_CHECK_INTERVAL = 25
PUBLICATION_DIGEST = 'publicationDigest'
SPRITE_INDEX = 'sprite-assets.json'
MAP_DIRECTORY = 'isloon-map-review'
MAP_INDEX = 'block-map-index.json'
MAP_ENTRY = 'map-review.html'
ANCHOR_PAGE = 'anchors.html'
LABEL_PATH = 'slime-assets/assets/ui/animation-labels.yaml'
MANAGER_TEMPLATE = 'frame-manager.html'
PAGE_PLACEHOLDER = '__MANAGER_PAGES__'
REVIEW_LOG = 'frontend-review.log'
WORKFLOW_REPO_ROOT = Path(__file__).resolve().parents[1]
REVIEW_DIRECTION_NAMES = ('down_left', 'down_right', 'up_left', 'up_right')
REVIEW_IMAGE_SUFFIXES = {'.png', '.jpg', '.jpeg', '.webp'}
# 검증된 block-map-index의 분류를 사용해 워크플로 시작 시 편집 DB를 다시 조회하지 않는다.
MAP_REVIEW_MENU = {'town': ('town-map-review', '도시맵 검수'), 'field': ('field-map-review', '필드맵 검수')}
REVIEW_HEARTBEAT_SECONDS = 5
SIX_FPS_CENTISECOND_DURATIONS_MS = frozenset({160, 170})
ACTOR_KIND = 'actorKind'
SCENERY_KIND = 'scenery'
REST_ENTRY_ACTION = 'rest-entry'
REST_KIND = 'human-rest'
MONSTER_KIND = 'monster'
MONSTER_PREFIX = MONSTER_KIND + '.'
SLIME_SPECIES = 'slime'
MONSTER_BASE_HEIGHT = 80
DEFAULT_MANAGEMENT_TOOL_PAGE_RECORDS = (
    {'id':'writer-agent','label':'헤르메스 문서 작업','path':'/writer-agent/','anchorEditor':False,'category':'writer-agent','uiMode':'react','description':'React · 문서 학습 · 아이디어 작성 · 실행 기록'},
    {'id':'expression-generator','label':'Qwen 2.1 표정 생성기','path':'/expression-generator/','category':'image-generation','uiMode':'react','description':'Qwen 2.1 · AU 표정 39종 · 참조 1~3장'},
)


def reject_duplicate_fields(object_field_pairs):
    parsed_object_record = {}
    for current_field_name, current_field_value in object_field_pairs:
        if current_field_name in parsed_object_record:
            raise ValueError(f'중복 필드: {current_field_name}')
        parsed_object_record[current_field_name] = current_field_value
    return parsed_object_record


def reject_nonfinite_number(invalid_number_text):
    raise ValueError(f'유한 숫자가 필요합니다: {invalid_number_text}')


def read_source_metadata(source_metadata_path):
    if source_metadata_path.suffix == '.yaml':
        class UniqueSourceMetadataLoader(yaml.SafeLoader):
            pass
        def construct_source_mapping(current_yaml_loader, current_mapping_node):
            current_yaml_loader.flatten_mapping(current_mapping_node)
            return reject_duplicate_fields(current_yaml_loader.construct_pairs(current_mapping_node, deep=True))
        UniqueSourceMetadataLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_source_mapping)
        return yaml.load(source_metadata_path.read_text(), Loader=UniqueSourceMetadataLoader)
    return json.loads(read_asset_bytes(source_metadata_path), object_pairs_hook=reject_duplicate_fields,
                      parse_constant=reject_nonfinite_number)


def require_record_fields(source_record_value, expected_field_names, source_context_text):
    if not isinstance(source_record_value, dict) or set(source_record_value) != set(expected_field_names):
        raise ValueError(f'{source_context_text}: 필수 필드 누락 또는 알 수 없는 필드')


def resolve_frontend_file(frontend_asset_root, requested_file_path):
    resolved_file_path = requested_file_path.resolve()
    if not resolved_file_path.is_relative_to(frontend_asset_root) or not (resolved_file_path.is_file() or resolved_file_path.name.endswith('.animation.json')):
        raise ValueError(f'에셋 파일 누락 또는 에셋 루트 밖 경로: {requested_file_path}')
    return resolved_file_path


def load_animation_labels(frontend_asset_root, *, pending_id=None):
    label_catalog_path = resolve_frontend_file(frontend_asset_root, frontend_asset_root/'animation-labels.yaml')
    class UniqueLabelLoader(yaml.SafeLoader):
        pass
    def construct_label_mapping(current_yaml_loader, current_mapping_node):
        current_yaml_loader.flatten_mapping(current_mapping_node)
        return reject_duplicate_fields(current_yaml_loader.construct_pairs(current_mapping_node, deep=True))
    UniqueLabelLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_label_mapping)
    label_catalog_data = yaml.load(label_catalog_path.read_text(), Loader=UniqueLabelLoader)
    require_record_fields(label_catalog_data, ('schemaVersion', 'animations'), '한국어 라벨 목록')
    if type(label_catalog_data['schemaVersion']) is not int or label_catalog_data['schemaVersion'] != 1 or not isinstance(label_catalog_data['animations'], list) or not label_catalog_data['animations']:
        raise ValueError('라벨 schemaVersion 1과 비어 있지 않은 animations 목록이 필요합니다.')
    animation_label_lookup = {}
    for animation_label_record in label_catalog_data['animations']:
        require_record_fields(animation_label_record, ('animationId', 'displayNameKo'), '애니메이션 라벨')
        animation_identifier_text = animation_label_record['animationId']
        display_label_text = animation_label_record['displayNameKo']
        if not isinstance(animation_identifier_text, str) or not animation_identifier_text.strip() or animation_identifier_text.strip() != animation_identifier_text:
            raise ValueError('라벨 animationId는 공백 없는 식별자 문자열이어야 합니다.')
        if animation_identifier_text in animation_label_lookup:
            raise ValueError(f'중복 라벨 ID: {animation_identifier_text}')
        if not isinstance(display_label_text, str) or not display_label_text.strip() or display_label_text != display_label_text.strip() or not any('가' <= current_character_value <= '힣' for current_character_value in display_label_text) or any(ord(current_character_value) < 32 for current_character_value in display_label_text):
            raise ValueError(f'한글이 포함된 한 줄 displayNameKo가 필요합니다: {animation_identifier_text}')
        animation_label_lookup[animation_identifier_text] = display_label_text
    add_character_labels(animation_label_lookup, frontend_asset_root.parent.parent, pending_id=pending_id)
    return animation_label_lookup


MISSING_LABEL_STAGE = 'missing-animation-label'


def resolve_review_label(identifier, labels, *, report_missing=None):
    label = find_animation_label(identifier, labels)
    if label:
        return label
    # 검수 화면만 누락을 표시하며 등록 검사는 계속 실패시킨다.
    if report_missing is not None:
        report_missing(identifier)
        return '한국어 라벨 미등록'
    raise ValueError(f'한국어 라벨 누락: {identifier} / slime-assets/assets/ui/animation-labels.yaml')


def monster_review_scale(animation_id: str, body_height: float | None) -> dict:
    """등록 높이에 이미 포함된 체급 배율을 검수 화면에서 한 번만 적용한다."""
    from slime_engine.units import HUGE, LARGE, MEDIUM, SMALL, resolve_size

    registered_sizes = {40: SMALL, MONSTER_BASE_HEIGHT: MEDIUM, 120: LARGE, 160: HUGE}
    if body_height is None:
        # 높이가 없는 이전 슬라임 검수본만 소형으로 표시한다.
        species = animation_id.split('.')[1]
        size = SMALL if species == SLIME_SPECIES else resolve_size(None, species)
        base_height = MONSTER_BASE_HEIGHT
    elif body_height in registered_sizes:
        size = registered_sizes[body_height]
        base_height = MONSTER_BASE_HEIGHT
    else:
        size = MEDIUM
        base_height = body_height
    return dict(actorKind=MONSTER_KIND, baseHeight=base_height, defaultSizeClass=size)


def load_animation_review(frontend_asset_root, animation_metadata_path):
    # 이미지 크기는 파일 헤더로 검증하며 원본 에셋은 수정하지 않는다.
    from PIL import Image
    animation_metadata_path = resolve_frontend_file(frontend_asset_root, animation_metadata_path)
    animation_source_data = read_source_metadata(animation_metadata_path)
    declared_reference_body_height = animation_source_data.get('referenceBodyHeight')
    declared_game_body_height = animation_source_data.get('gameBodyHeight')
    packed_sheet_manifest_data = None
    if 'sheets' in animation_source_data:
        packed_fields = {'animationId', 'version', 'referenceBodyHeight', 'gameBodyHeight', 'sheets', 'frames', 'clips', 'poseReviewStatus'}
        if set(animation_source_data) not in (packed_fields, packed_fields | {'markers'}):
            raise ValueError(f'{animation_metadata_path}: 필수 필드 누락 또는 알 수 없는 필드')
        if not isinstance(animation_source_data['sheets'], list) or not animation_source_data['sheets']:
            raise ValueError(f'{animation_metadata_path}: sheets 목록이 필요합니다.')
        packed_direction_records = []
        packed_direction_images = {}
        packed_sheet_size = None
        for packed_sheet_record in animation_source_data['sheets']:
            require_record_fields(packed_sheet_record, ('image', 'width', 'height', 'sha256', 'directions', 'managementId'), '패킹 시트')
            if not isinstance(packed_sheet_record['image'], str) or Path(packed_sheet_record['image']).name != packed_sheet_record['image'] or not isinstance(packed_sheet_record['sha256'], str) or len(packed_sheet_record['sha256']) != 64 or not isinstance(packed_sheet_record['directions'], list):
                raise ValueError('패킹 시트 이미지·해시·방향 형식이 잘못되었습니다.')
            current_sheet_size = (packed_sheet_record['width'], packed_sheet_record['height'])
            if any(type(current_dimension_value) is not int or current_dimension_value < 1 for current_dimension_value in current_sheet_size):
                raise ValueError('패킹 시트 크기는 양의 정수여야 합니다.')
            if packed_sheet_size is None:
                packed_sheet_size = current_sheet_size
            elif packed_sheet_size != current_sheet_size:
                raise ValueError('현재 검수기는 같은 크기의 패킹 시트만 지원합니다.')
            for current_direction_name in packed_sheet_record['directions']:
                if current_direction_name not in REVIEW_DIRECTION_NAMES or current_direction_name in packed_direction_images:
                    raise ValueError('패킹 시트 방향이 잘못되었거나 중복되었습니다.')
                packed_direction_images[current_direction_name] = packed_sheet_record['image']
                packed_direction_records.append({'direction': current_direction_name, 'image': packed_sheet_record['image'], 'sha256': packed_sheet_record['sha256']})
        if set(packed_direction_images) != set(REVIEW_DIRECTION_NAMES):
            raise ValueError('패킹 시트는 네 방향을 모두 포함해야 합니다.')
        normalized_frame_records = []
        for packed_frame_record in animation_source_data['frames']:
            required_packed_frame_fields = {'frameId', 'anchor', 'anchorStatus', 'sha256', 'regenerated', 'texture', 'rect', 'poseReviewStatus'}
            allowed_packed_frame_fields = required_packed_frame_fields | {'managementId'}
            if not isinstance(packed_frame_record, dict) or not required_packed_frame_fields.issubset(packed_frame_record) or set(packed_frame_record) - allowed_packed_frame_fields:
                raise ValueError('패킹 프레임: 필수 필드 누락 또는 알 수 없는 필드')
            packed_direction_name = packed_frame_record['frameId'].rsplit('.', 1)[0] if isinstance(packed_frame_record['frameId'], str) else ''
            if packed_direction_name not in packed_direction_images or packed_frame_record['texture'] != packed_direction_images[packed_direction_name]:
                raise ValueError('패킹 프레임 texture와 방향 시트가 일치하지 않습니다.')
            normalized_frame_records.append({current_field_name: packed_frame_record[current_field_name] for current_field_name in ('frameId', 'rect', 'anchor')})
        animation_source_data = {'animationId': animation_source_data['animationId'], 'version': animation_source_data['version'], 'sheet': {'width': packed_sheet_size[0], 'height': packed_sheet_size[1]}, 'frames': normalized_frame_records, 'clips': animation_source_data['clips'], **({'markers': animation_source_data['markers']} if 'markers' in animation_source_data else {})}
        packed_sheet_manifest_data = {'sheets': packed_direction_records}
    animation_fields = {'animationId', 'version', 'sheet', 'frames', 'clips'}
    if not isinstance(animation_source_data, dict) or not animation_fields.issubset(animation_source_data) or set(animation_source_data) - animation_fields - {'markers', 'fps', 'historyId'}:
        raise ValueError(f'{animation_metadata_path}: 필수 필드 누락 또는 알 수 없는 필드')
    if 'historyId' in animation_source_data and (
            animation_source_data['version'] not in ('main', 'v1') or not isinstance(animation_source_data['historyId'], str)
            or not re.fullmatch(r'[A-Za-z0-9_-]{1,80}', animation_source_data['historyId'])):
        raise ValueError(f'{animation_metadata_path}: 확정 시트 이력 ID 오류')
    if 'fps' in animation_source_data and (type(animation_source_data['fps']) is not int or animation_source_data['fps'] < 1):
        raise ValueError(f'{animation_metadata_path}: fps는 양의 정수여야 합니다.')
    for identity_field_name in ('animationId', 'version'):
        if not isinstance(animation_source_data[identity_field_name], str) or not animation_source_data[identity_field_name].strip():
            raise ValueError(f'{animation_metadata_path}: {identity_field_name} 문자열이 필요합니다.')
    require_record_fields(animation_source_data['sheet'], ('width', 'height'), '시트 크기')
    if any(type(dimension_pixel_value) is not int or dimension_pixel_value < 1 for dimension_pixel_value in animation_source_data['sheet'].values()):
        raise ValueError('시트 크기는 양의 정수여야 합니다.')
    current_ledger_source = read_actor_source(animation_metadata_path)
    if current_ledger_source:
        current_source_record,_,current_image_record=current_ledger_source
        if current_source_record.get('sheetHistoryId') != animation_source_data.get('historyId'):
            raise ValueError(f'{animation_metadata_path}: 시트 출처 이력 불일치')
        source_manifest_path=animation_metadata_path
        source_manifest_data={**current_source_record,'image':Path(current_image_record[2]).name,'sha256':current_image_record[3]}
    else:
        versioned_source_stem = animation_metadata_path.name.removesuffix('.animation.json') + '.source'
        versioned_manifest_candidates = [animation_metadata_path.with_name(versioned_source_stem + current_extension_name) for current_extension_name in ('.yaml', '.json')]
        source_manifest_candidates = versioned_manifest_candidates if any(current_manifest_path.exists() for current_manifest_path in versioned_manifest_candidates) else [animation_metadata_path.with_name(current_source_filename) for current_source_filename in ('source.yaml', 'source.json')]
        existing_manifest_paths = [current_manifest_path for current_manifest_path in source_manifest_candidates if current_manifest_path.exists()]
        if len(existing_manifest_paths) > 1:
            raise ValueError(f'{animation_metadata_path.parent}: source.yaml과 source.json 원본이 중복되었습니다.')
        source_manifest_path = existing_manifest_paths[0] if existing_manifest_paths else source_manifest_candidates[0]
        source_manifest_data = packed_sheet_manifest_data if packed_sheet_manifest_data is not None else (read_source_metadata(resolve_frontend_file(frontend_asset_root, source_manifest_path)) if source_manifest_path.exists() else {})
    if not isinstance(source_manifest_data, dict):
        raise ValueError(f'{source_manifest_path}: 객체가 필요합니다.')
    source_reference_body_height = source_manifest_data.get('referenceBodyHeight', declared_reference_body_height)
    source_game_body_height = source_manifest_data.get('gameBodyHeight', declared_game_body_height)
    selected_clip_directions = {current_clip_record['direction'] for current_clip_record in animation_source_data['clips']}
    if selected_clip_directions not in ({'down_left'}, {'down_right'}, set(REVIEW_DIRECTION_NAMES)):
        raise ValueError('정면 대각 단일 방향 또는 네 방향 클립이 필요합니다.')
    direction_sheet_paths = {}
    expected_sheet_hashes = {}
    if 'sheets' in source_manifest_data:
        if not isinstance(source_manifest_data['sheets'], list) or len(source_manifest_data['sheets']) != 4:
            raise ValueError('출처 메타데이터의 sheets는 네 방향 목록이어야 합니다.')
        for source_sheet_record in source_manifest_data['sheets']:
            require_record_fields(source_sheet_record, ('direction', 'image', 'sha256'), '방향별 시트')
            current_direction_name = source_sheet_record['direction']
            source_image_name = source_sheet_record['image']
            if current_direction_name not in REVIEW_DIRECTION_NAMES or current_direction_name in direction_sheet_paths:
                raise ValueError('시트 방향이 잘못되었거나 중복되었습니다.')
            if not isinstance(source_image_name, str) or Path(source_image_name).name != source_image_name:
                raise ValueError('시트 경로는 같은 폴더의 파일명이어야 합니다.')
            direction_sheet_paths[current_direction_name] = resolve_frontend_file(frontend_asset_root, animation_metadata_path.with_name(source_image_name))
            expected_sheet_hashes[current_direction_name] = source_sheet_record['sha256']
    else:
        # 앵커 메타데이터의 버전명과 이미지명이 달라도 명시된 원본을 사용한다.
        single_sheet_filename = source_manifest_data.get('image', animation_metadata_path.name.removesuffix('.animation.json')+'.png')
        if not isinstance(single_sheet_filename, str) or not single_sheet_filename or Path(single_sheet_filename).name != single_sheet_filename:
            raise ValueError('단일 시트 image는 같은 폴더의 파일명이어야 합니다.')
        single_sheet_path = resolve_frontend_file(frontend_asset_root, animation_metadata_path.with_name(single_sheet_filename))
        direction_sheet_paths = {current_direction_name: single_sheet_path for current_direction_name in selected_clip_directions}
        if 'sha256' in source_manifest_data:
            expected_sheet_hashes = {current_direction_name: source_manifest_data['sha256'] for current_direction_name in selected_clip_directions}
    source_sheet_records = []
    for current_direction_name, current_sheet_path in direction_sheet_paths.items():
        if current_sheet_path.suffix.lower() not in REVIEW_IMAGE_SUFFIXES:
            raise ValueError(f'지원하지 않는 이미지 형식: {current_sheet_path}')
        with Image.open(current_sheet_path) as current_sheet_image:
            if current_sheet_image.size != (animation_source_data['sheet']['width'], animation_source_data['sheet']['height']):
                raise ValueError(f'시트 크기 불일치: {current_sheet_path}')
        actual_sheet_hash = hashlib.sha256(current_sheet_path.read_bytes()).hexdigest()
        if current_direction_name in expected_sheet_hashes and expected_sheet_hashes[current_direction_name] != actual_sheet_hash:
            raise ValueError(f'시트 해시 불일치: {current_sheet_path}')
        source_sheet_records.append({'direction': current_direction_name, 'image': current_sheet_path.name, 'sha256': actual_sheet_hash})
    animation_frame_records = animation_source_data['frames']
    animation_clip_records = animation_source_data['clips']
    if not isinstance(animation_frame_records, list) or not animation_frame_records or not isinstance(animation_clip_records, list) or not animation_clip_records:
        raise ValueError('프레임 목록과 방향별 클립이 필요합니다.')
    source_frame_lookup = {}
    for current_frame_record in animation_frame_records:
        require_record_fields(current_frame_record, ('frameId', 'rect', 'anchor'), '프레임')
        current_frame_identifier = current_frame_record['frameId']
        if not isinstance(current_frame_identifier, str) or current_frame_identifier in source_frame_lookup:
            raise ValueError('잘못되었거나 중복된 프레임 ID')
        require_record_fields(current_frame_record['rect'], ('x', 'y', 'width', 'height'), '셀 영역')
        current_frame_bounds = current_frame_record['rect']
        if any(type(current_pixel_value) is not int or current_pixel_value < (1 if current_field_name in ('width', 'height') else 0) for current_field_name, current_pixel_value in current_frame_bounds.items()):
            raise ValueError('셀 영역은 유효한 정수여야 합니다.')
        if any(current_frame_bounds[current_axis_name]+current_frame_bounds[current_size_name] > animation_source_data['sheet'][current_size_name] for current_axis_name, current_size_name in (('x', 'width'), ('y', 'height'))):
            raise ValueError('셀이 시트 경계를 벗어납니다.')
        require_record_fields(current_frame_record['anchor'], ('x', 'y'), '앵커')
        if any(type(current_coordinate_value) not in (int, float) or not math.isfinite(current_coordinate_value) for current_coordinate_value in current_frame_record['anchor'].values()):
            raise ValueError('앵커는 유한한 숫자여야 합니다.')
        source_frame_lookup[current_frame_identifier] = current_frame_record
    review_frame_records = []
    seen_direction_actions = set()
    seen_clip_identifiers = set()
    seen_frame_identifiers = set()
    frame_duration_values = set()
    current_frame_durations = []
    for current_clip_record in animation_clip_records:
        require_record_fields(current_clip_record, ('clipId', 'action', 'direction', 'frames', 'loop', 'nextClipId'), '클립')
        current_direction_name = current_clip_record['direction']
        if current_direction_name not in REVIEW_DIRECTION_NAMES or (current_direction_name, current_clip_record['action']) in seen_direction_actions:
            raise ValueError('클립 방향이 잘못되었거나 중복되었습니다.')
        if any(not isinstance(current_clip_record[current_field_name], str) or not current_clip_record[current_field_name] for current_field_name in ('clipId', 'action')) or type(current_clip_record['loop']) is not bool or current_clip_record['nextClipId'] is not None:
            raise ValueError('현재 검수기는 독립적인 반복 또는 종료 고정 클립만 지원합니다.')
        if not isinstance(current_clip_record['frames'], list) or not current_clip_record['frames']:
            raise ValueError('클립 프레임 목록이 필요합니다.')
        if current_clip_record['clipId'] in seen_clip_identifiers:
            raise ValueError('중복 클립 ID입니다.')
        seen_clip_identifiers.add(current_clip_record['clipId'])
        seen_direction_actions.add((current_direction_name, current_clip_record['action']))
        for clip_frame_record in current_clip_record['frames']:
            require_record_fields(clip_frame_record, ('frameId', 'durationMs'), '클립 프레임')
            current_frame_identifier = clip_frame_record['frameId']
            if not isinstance(current_frame_identifier, str) or current_frame_identifier not in source_frame_lookup:
                raise ValueError(f'{animation_metadata_path}: 등록되지 않은 프레임 참조 {current_frame_identifier!r}')
            frame_prefix, _, frame_index = current_frame_identifier.rpartition('.')
            single_direction_frame = len(selected_clip_directions) == 1 and frame_prefix in ('frame', current_clip_record['action']) and frame_prefix not in REVIEW_DIRECTION_NAMES and frame_index.isdecimal()
            if not single_direction_frame and not current_frame_identifier.startswith(current_direction_name + '.'):
                raise ValueError(f'{animation_metadata_path}: {current_direction_name} 방향과 프레임 {current_frame_identifier!r} 불일치')
            if type(clip_frame_record['durationMs']) is not int or clip_frame_record['durationMs'] < 1:
                raise ValueError('프레임 시간은 양의 정수여야 합니다.')
            frame_duration_values.add(clip_frame_record['durationMs'])
            current_frame_durations.append(clip_frame_record['durationMs'])
            if current_frame_identifier in seen_frame_identifiers:
                continue
            seen_frame_identifiers.add(current_frame_identifier)
            current_frame_record = source_frame_lookup[current_frame_identifier]
            review_frame_records.append({**current_frame_record, 'durationMs':clip_frame_record['durationMs'], 'direction': current_direction_name, 'image': direction_sheet_paths[current_direction_name].name, 'contacts': [dict(current_frame_record['anchor']), dict(current_frame_record['anchor'])], 'endpoints': []})
    # 6fps를 밀리초(166·167) 또는 10ms 단위(160·170)로 반올림한 등록 시간을 그대로 보존한다.
    duration_spread = max(frame_duration_values) - min(frame_duration_values)
    if duration_spread > 1 and frame_duration_values != SIX_FPS_CENTISECOND_DURATIONS_MS:
        raise ValueError(f'{animation_metadata_path}: 지원하지 않는 프레임 시간 조합(ms) {sorted(frame_duration_values)}')
    unused_frames = set(source_frame_lookup) - seen_frame_identifiers
    if unused_frames:
        raise ValueError(f'{animation_metadata_path}: 클립에서 참조하지 않은 프레임 {sorted(unused_frames)}')
    if 'markers' in animation_source_data:
        from workflow.domains.character_animation.sprite_sheet_editor import validate_sprite_frame_markers
        validate_sprite_frame_markers(animation_source_data['markers'], animation_source_data)
    animation_identifier_text = animation_source_data['animationId']
    if source_game_body_height is not None and (type(source_game_body_height) not in (int, float) or not math.isfinite(source_game_body_height) or source_game_body_height <= 0):
        raise ValueError(f'{animation_metadata_path}: gameBodyHeight는 양의 유한 숫자이어야 합니다.')
    if animation_identifier_text.startswith(CHARACTER_NAMESPACE + '.') and any(
        clip['action'] == REST_ENTRY_ACTION for clip in animation_source_data['clips']
    ):
        if type(source_reference_body_height) not in (int, float) or not math.isfinite(source_reference_body_height) or source_reference_body_height <= 0:
            raise ValueError('휴식 에셋의 referenceBodyHeight가 필요합니다.')
        runtime_scale_metadata = {ACTOR_KIND: REST_KIND, 'baseHeight': source_game_body_height or 80, 'sourceHeight': source_reference_body_height, 'defaultSizeClass': 'medium'}
    elif animation_identifier_text.startswith('scenery.'):
        runtime_scale_metadata = {ACTOR_KIND: SCENERY_KIND, 'baseHeight': 80, 'sourceHeight': animation_source_data['frames'][0]['rect']['height'], 'defaultSizeClass': 'medium'}
    elif animation_identifier_text.startswith(MONSTER_PREFIX):
        runtime_scale_metadata = monster_review_scale(animation_identifier_text, source_game_body_height)
        if source_reference_body_height is None:
            runtime_scale_metadata['sourceHeightMultiplier'] = 0.75
        elif type(source_reference_body_height) in (int, float) and math.isfinite(source_reference_body_height) and source_reference_body_height > 0:
            runtime_scale_metadata['sourceHeight'] = source_reference_body_height
        else:
            raise ValueError(f'{animation_metadata_path}: 몬스터 referenceBodyHeight는 양의 유한 숫자이어야 합니다.')
    else:
        if type(source_reference_body_height) not in (int, float) or not math.isfinite(source_reference_body_height) or source_reference_body_height <= 0:
            raise ValueError(f'{animation_metadata_path}: 게임 출력 비율에 필요한 referenceBodyHeight가 없습니다.')
        runtime_scale_metadata = {'actorKind': 'human', 'baseHeight': source_game_body_height or 60, 'sourceHeight': source_reference_body_height, 'defaultSizeClass': 'medium'}
    review_source_metadata = {'coordinateMode': 'anchor', 'registeredSource': True, 'animationId': animation_identifier_text, 'animationVersion': animation_source_data['version'], 'artifactType': 'character-animation-anchor-review', 'exportFilename': animation_metadata_path.name.removesuffix('.animation.json')+'-anchor-review.json', 'clips': animation_clip_records, 'frameDurationMs': sum(current_frame_durations)/len(current_frame_durations), 'sheets': source_sheet_records, 'runtimeScale': runtime_scale_metadata, 'description': '프론트엔드 등록 메타데이터의 앵커 검수. 원본 소수 좌표를 유지하며 클릭 지정은 정수 픽셀을 사용합니다. 좌표 저장 시 등록 에셋 앵커·버전·게임 잠금 해시와 검수 화면을 함께 갱신합니다.'}
    if 'markers' in animation_source_data:
        review_source_metadata['markers'] = animation_source_data['markers']
    return review_frame_records, review_source_metadata, set(direction_sheet_paths.values())


def generated_review_path(path):
    return (path.name in {ENTRY, SPRITE_INDEX, SOURCE, REVIEW_LOG, MAP_DIRECTORY}
            or bool(UI_DIRECTORY.fullmatch(path.name) or re.fullmatch(r'animation-\d+', path.name)))


def clear_generated_review_files(output_review_directory):
    """재생성 가능한 화면만 지우고 사용자의 이미지 생성 이력은 보존한다."""
    output_review_directory.mkdir(parents=True, exist_ok=True)
    for current_review_path in output_review_directory.iterdir():
        # 소유한 화면 산출물만 삭제한다. 새 생성기·서버 기록은 기본적으로 보존한다.
        if not generated_review_path(current_review_path):
            continue
        if current_review_path.is_dir() and not current_review_path.is_symlink():
            shutil.rmtree(current_review_path)
        else:
            current_review_path.unlink()


def build_frontend_review(frontend_repository_path, ui_bundle_directory=None):
    # 독립 GUI 실행들이 공유 산출물을 동시에 지우거나 작성하지 않도록 한다.
    lock_directory = WORKFLOW_REPO_ROOT / '.tmp'
    lock_directory.mkdir(parents=True, exist_ok=True)
    with (lock_directory / 'frontend-review-build.lock').open('a') as lock_handle:
        fcntl.flock(lock_handle.fileno(), fcntl.LOCK_EX)
        return _build_frontend_review_locked(frontend_repository_path, ui_bundle_directory)


def _build_frontend_review_locked(frontend_repository_path, ui_bundle_directory=None):
    live = WORKFLOW_REPO_ROOT / '.tmp' / 'manager-current'
    with tempfile.TemporaryDirectory(dir=live.parent, prefix='review-stage-') as tmp:
        staged = Path(tmp) / 'new'
        staged.mkdir()
        previous = None
        if ui_bundle_directory and os.environ.get(UI_ONLY) == '1':
            previous = reusable_source(live, frontend_repository_path)
            if previous is None:
                print('기존 검수 산출물이 불완전하여 전체 빌드로 전환합니다.', flush=True)
        if previous is None:
            with publication_read(frontend_repository_path):
                _render_frontend_review(frontend_repository_path, ui_bundle_directory, staged)
        else:
            render_ui_update(previous, ui_bundle_directory, staged, live)
        with checked_publication(frontend_repository_path):
            publish_review(staged, live, ui_only=previous is not None)
    return live


def reusable_source(live: Path, frontend: Path) -> dict | None:
    """발행 잠금 안에서 동일 저장소의 맵과 애니메이션이 남아 있는지 확인한다."""
    required = (live / SPRITE_INDEX, live / MAP_DIRECTORY / MAP_INDEX,
                live / MAP_DIRECTORY / MAP_ENTRY, live / REVIEW_LOG)
    if live.is_symlink() or not all(path.is_file() for path in required):
        return None
    try:
        source = json.loads((live / SOURCE).read_bytes())
        if SOURCE_GENERATION.get() and source.get(PUBLICATION_DIGEST) != SOURCE_GENERATION.get():
            return None
        if source['frontendRepository'] != str(source_frontend(frontend).resolve()) or not source['assets']:
            return None
        if not source['pages'] or not all(isinstance(page.get('path'), str) for page in source['pages']):
            return None
        for index in range(1, len(source['assets']) + 1):
            if not (live / f'animation-{index}' / ANCHOR_PAGE).is_file():
                return None
        return source
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return None


def write_manager(staged: Path, source: dict, styles: str):
    template = resolve_review_ui_asset(MANAGER_TEMPLATE).read_text()
    template = template.replace('</style>', '</style><style>'+styles+'</style>', 1)
    pages = json.dumps(source['pages'], ensure_ascii=False).replace('<', '\\u003c')
    (staged / ENTRY).write_text(template.replace(PAGE_PLACEHOLDER, pages))
    (staged / SOURCE).write_text(json.dumps(source, ensure_ascii=False, indent=2))


def render_ui_update(source: dict, bundle: Path, staged: Path, live: Path):
    """기존 메뉴에서 번들 항목만 제자리 교체하고 라벨 경고를 상태 조회에 유지한다."""
    from workflow.import_ui_bundle import import_ui_bundle

    def trace(stage, message):
        print(f'{datetime.now().isoformat()}/frontend-review/{stage} {message}', flush=True)

    for line in (live / REVIEW_LOG).read_text().splitlines():
        if f'/frontend-review/{MISSING_LABEL_STAGE} ' in line:
            print(line, flush=True)
    pages = []
    replacement = import_ui_bundle(bundle, staged, trace)
    for page in source['pages']:
        if UI_DIRECTORY.fullmatch(page['path'].partition('/')[0]):
            pages.extend(replacement)
            replacement = []
        else:
            pages.append(page)
    source['pages'] = pages + replacement
    write_manager(staged, source, read_review_shared_styles())


def publish_review(staged, live, *, ui_only=False):
    """빌드가 끝난 뒤에만 관리 대상 파일을 교체하고 메뉴를 마지막에 게시한다."""
    live.mkdir(exist_ok=True)
    if live.is_symlink():
        raise ValueError('검수 경로에 심볼릭 링크를 사용할 수 없습니다.')
    new = {p.name for p in staged.iterdir()}
    if not {SOURCE, ENTRY} <= new or not all(
            generated_review_path(p) for p in staged.iterdir()):
        raise ValueError('검수 산출물 구성을 확인하세요.')
    old = {p.name for p in live.iterdir() if generated_review_path(p)}
    if ui_only:
        old = {name for name in old if name in {SOURCE, ENTRY} or UI_DIRECTORY.fullmatch(name)}
    for name in old:
        if UI_DIRECTORY.fullmatch(name):
            retain_review_bundle(live / name, live.parent / BUNDLE_DIRECTORY)
    order = sorted(new - {SOURCE, ENTRY}) + [
        ENTRY, SOURCE] + sorted(old - new)
    backup = staged.parent / 'previous'
    backup.mkdir()
    moved = []
    try:
        for name in order:
            target = live / name
            if name in old:
                if target.is_file() and not target.is_symlink() and name in new:
                    (backup / name).hardlink_to(target)
                else:
                    target.rename(backup / name)
            moved.append(name)
            if name in new:
                (staged / name).replace(target)
    except BaseException:
        for name in reversed(moved):
            target = live / name
            if name in new and not (staged / name).exists():
                target.rename(staged / name)
            if name in old:
                (backup / name).replace(target)
        raise


def check_review_map_inputs() -> None:
    """전체 렌더 전에 불일치를 차단한다. 렌더 도중의 변경은 기존 맵 검증에서 다시 확인한다."""
    from workflow.domains.map_assets.source_consistency import inspect_hermes_map_sources

    root = Path(os.environ.get(ASSET_ROOT_VARIABLE, DEFAULT_ASSET_REPOSITORY)).resolve()
    lock = resolve_map_consumer_lock(root)
    try:
        result = inspect_hermes_map_sources(root, lock)
    except subprocess.CalledProcessError as error:
        raise ValueError(f'맵 등록부 조회 실패 (종료 코드 {error.returncode}). 원장 발행 상태를 확인하세요.') from error
    if result['status'] != MAP_SOURCES_MATCHED:
        paths = result.get('mismatched_paths', [])
        detail = ', '.join(paths) if paths else result['note']
        raise ValueError(f'맵 원본·등록부·소비자 잠금 사전 검사 실패 ({lock}): {detail}')


def _render_frontend_review(frontend_repository_path, ui_bundle_directory, output_review_directory):
    frontend_repository_path = frontend_repository_path.resolve()
    frontend_asset_root = frontend_repository_path.parent/'slime-assets/assets/ui'
    if not (frontend_repository_path/'package.json').is_file() or not frontend_asset_root.is_dir():
        raise ValueError('package.json과 인접 slime-assets/assets/ui가 있는 프론트엔드 저장소를 지정하세요.')
    check_review_map_inputs()
    registered_sprite_root, locked_sprite_sources = load_review_sprite_sources(frontend_repository_path)
    animation_metadata_paths = [frontend_repository_path/current_relative_path for current_relative_path in sorted(locked_sprite_sources) if current_relative_path.endswith('.animation.json')]
    if not animation_metadata_paths:
        raise ValueError(f'애니메이션 메타데이터가 없습니다: {frontend_asset_root}')
    execution_log_path = output_review_directory/REVIEW_LOG
    trace_write_lock = threading.Lock()
    heartbeat_stop_event = threading.Event()
    completed_asset_count = [0]
    def emit_review_trace(trace_stage_name, trace_message_text):
        trace_output_line = f'{datetime.now().isoformat()}/frontend-review/{trace_stage_name} {trace_message_text}'
        with trace_write_lock:
            print(trace_output_line, flush=True)
            with execution_log_path.open('a') as execution_log_stream:
                execution_log_stream.write(trace_output_line+'\n')
    def emit_review_heartbeat():
        while not heartbeat_stop_event.wait(REVIEW_HEARTBEAT_SECONDS):
            emit_review_trace('heartbeat', f'assets={completed_asset_count[0]}/{len(animation_metadata_paths)} log_bytes={execution_log_path.stat().st_size}')
    emit_review_trace('start', str(frontend_repository_path))
    heartbeat_worker_thread = threading.Thread(target=emit_review_heartbeat, daemon=True)
    heartbeat_worker_thread.start()
    try:
        animation_label_lookup = load_animation_labels(frontend_asset_root)
        shared_review_styles = read_review_shared_styles()
        anchor_template_text = read_animation_anchor_template().replace('</style>', '</style><style>'+shared_review_styles+'</style>', 1)
        game_render_metrics = load_game_render_metrics(frontend_repository_path)
        manager_page_records = []
        discovered_source_records = []
        sprite_asset_records = []
        for animation_sequence_index, animation_metadata_path in enumerate(animation_metadata_paths):
            # 긴 렌더링 중 세대가 바뀌면 남은 시트를 읽기 전에 임시 결과를 버린다.
            if animation_sequence_index % PUBLICATION_CHECK_INTERVAL == 0:
                verify_publication(frontend_repository_path)
            relative_metadata_path = animation_metadata_path.relative_to(frontend_repository_path).as_posix()
            registered_metadata_path, metadata_provenance_record = locked_sprite_sources[relative_metadata_path]
            review_frame_records, review_source_metadata, source_image_paths = load_animation_review(registered_sprite_root, registered_metadata_path)
            related_source_records = {current_source_path: current_provenance_record for current_source_path, current_provenance_record in locked_sprite_sources.values()}
            if any(current_source_path not in related_source_records for current_source_path in source_image_paths):
                raise ValueError('검수 시트가 스프라이트 잠금 목록에 없습니다.')
            review_source_metadata['metadataPath'] = registered_metadata_path.relative_to(registered_sprite_root.parent).as_posix()
            review_source_metadata['metadataSha256'] = metadata_provenance_record['sha256']
            review_source_metadata['provenance'] = {
                'animation': metadata_provenance_record,
                'files': [current_provenance_record for current_source_path, current_provenance_record in locked_sprite_sources.values() if current_source_path.parent == registered_metadata_path.parent],
            }
            review_source_metadata['gameRenderMetrics'] = game_render_metrics
            runtime_scale_metadata = review_source_metadata['runtimeScale']
            if runtime_scale_metadata[ACTOR_KIND] not in (SCENERY_KIND, MONSTER_KIND):
                runtime_scale_metadata['baseHeight'] = game_render_metrics['characterHeight'] * (game_render_metrics['restHeightRatio'] if runtime_scale_metadata[ACTOR_KIND] == REST_KIND else 1)
            animation_identifier_text = review_source_metadata['animationId']
            review_source_metadata['displayNameKo'] = resolve_review_label(
                animation_identifier_text, animation_label_lookup,
                report_missing=lambda identifier: emit_review_trace(MISSING_LABEL_STAGE, identifier),
            )
            page_identifier_text = f'animation-{animation_sequence_index+1}'
            destination_asset_directory = output_review_directory/page_identifier_text
            destination_asset_directory.mkdir()
            for source_image_path in source_image_paths:
                link_or_copy_review_file(source_image_path, destination_asset_directory/source_image_path.name)
            rendered_page_text = anchor_template_text.replace('__FRAME_RECORDS__', json.dumps(review_frame_records, ensure_ascii=False).replace('<', '\\u003c')).replace('__SOURCE_METADATA__', json.dumps(review_source_metadata, ensure_ascii=False).replace('<', '\\u003c'))
            (destination_asset_directory/ANCHOR_PAGE).write_text(rendered_page_text)
            sprite_asset_records.append({'id':'asset:'+animation_identifier_text,'label':review_source_metadata['displayNameKo']+' '+review_source_metadata['animationVersion'],'fps':1000/review_source_metadata['frameDurationMs'],'frames':[{**frame_record_value,'url':'/'+page_identifier_text+'/'+frame_record_value['image']} for frame_record_value in review_frame_records],'source':review_source_metadata})
            relative_metadata_path = animation_metadata_path.relative_to(frontend_repository_path).as_posix()
            manager_page_records.append({'id': page_identifier_text, 'label': review_source_metadata['displayNameKo']+' · '+review_source_metadata['animationVersion'], 'path': page_identifier_text+'/'+ANCHOR_PAGE, 'anchorEditor': True, 'category': 'animation-tool', 'uiMode':'static', 'description':'React · '+animation_identifier_text+' · '+relative_metadata_path})
            discovered_source_records.append({'metadata': relative_metadata_path, 'displayNameKo': review_source_metadata['displayNameKo'], 'sha256': metadata_provenance_record['sha256'], 'sheets': review_source_metadata['sheets'], 'provenance': review_source_metadata['provenance']})
            completed_asset_count[0] += 1
            emit_review_trace('asset', relative_metadata_path)
        # 캐릭터별 동작을 통합하되 동작별 저장 출처와 기존 주소를 유지한다.
        for character_identifier_prefix, character_display_name in (('character.default.', '가람'), ('character.female.', '여성 캐릭터')):
            character_action_records = [current_asset_record for current_asset_record in sprite_asset_records if current_asset_record['source']['animationId'].startswith(character_identifier_prefix)]
            if character_action_records:
                character_page_identifiers = [current_asset_record['frames'][0]['url'].split('/')[1] for current_asset_record in character_action_records]
                for current_action_record in character_action_records:
                    current_page_identifier = current_action_record['frames'][0]['url'].split('/')[1]
                    current_source_metadata = {**current_action_record['source'], 'actionReviews': character_action_records, 'defaultActionId': current_action_record['id']}
                    current_rendered_page = anchor_template_text.replace('__FRAME_RECORDS__', json.dumps(current_action_record['frames'], ensure_ascii=False).replace('<', '\\u003c')).replace('__SOURCE_METADATA__', json.dumps(current_source_metadata, ensure_ascii=False).replace('<', '\\u003c'))
                    (output_review_directory/current_page_identifier/ANCHOR_PAGE).write_text(current_rendered_page)
                manager_page_records = [current_page_record for current_page_record in manager_page_records if current_page_record['id'] not in character_page_identifiers[1:]]
                next(current_page_record for current_page_record in manager_page_records if current_page_record['id']==character_page_identifiers[0]).update(label=character_display_name+' · 애니메이션 통합 검수', description='React · 대기·휴식·걷기 · 방향 선택 · 동작별 좌표 편집·에셋 직접 적용')
        (output_review_directory/SPRITE_INDEX).write_text(json.dumps({'assets':sprite_asset_records},ensure_ascii=False))
        if __package__:
            from .build_map_review import build_map_review
        else:
            from build_map_review import build_map_review
        isloon_review_directory = build_map_review(output_root=output_review_directory/MAP_DIRECTORY)
        map_review_relative_path=isloon_review_directory.relative_to(output_review_directory).as_posix()+'/'+MAP_ENTRY
        map_index_record=json.loads((isloon_review_directory/MAP_INDEX).read_text(encoding='utf-8'))
        for current_map_record in map_index_record:
            current_map_identifier=current_map_record['id']
            current_review_category, current_review_label = MAP_REVIEW_MENU[current_map_record['kind']]
            manager_page_records.append({'id': f'map-review-{current_map_identifier}', 'label': current_map_record['name']+' · '+current_review_label, 'path': map_review_relative_path+f'?map={current_map_identifier}&townPage=1', 'anchorEditor': False, 'category': current_review_category, 'uiMode':'react', 'frameIdentifier':'map-review', 'frameQuery':f'map={current_map_identifier}&townPage=1', 'description': 'React · '+current_map_record['name']+' 전용 검수 · 타일 연결 · 건물 충돌 검수'})
        emit_review_trace('tile-map-review', str(isloon_review_directory.relative_to(WORKFLOW_REPO_ROOT)))
        if __package__:
            from .build_animation_tools import build_animation_tools
        else:
            from build_animation_tools import build_animation_tools
        manager_page_records.extend(build_animation_tools(output_review_directory))
        if ui_bundle_directory is not None:
            if __package__:
                from .import_ui_bundle import import_ui_bundle
            else:
                from import_ui_bundle import import_ui_bundle
            manager_page_records.extend(import_ui_bundle(ui_bundle_directory, output_review_directory, emit_review_trace))
        existing_page_identifier_values={current_page_record['id'] for current_page_record in manager_page_records}
        manager_page_records.extend(current_page_record for current_page_record in DEFAULT_MANAGEMENT_TOOL_PAGE_RECORDS if current_page_record['id'] not in existing_page_identifier_values)
        write_manager(output_review_directory, {
            'frontendRepository': str(source_frontend(frontend_repository_path)),
            PUBLICATION_DIGEST: SOURCE_GENERATION.get(),
            'labelCatalog': {'path': LABEL_PATH, 'sha256': hashlib.sha256(
                (frontend_repository_path.parent / LABEL_PATH).read_bytes()).hexdigest()},
            'assets': discovered_source_records,
            'pages': manager_page_records,
        }, shared_review_styles)
        emit_review_trace('complete', str(output_review_directory/ENTRY))
        return output_review_directory
    except Exception:
        emit_review_trace('failure', traceback.format_exc())
        print('\n'.join(execution_log_path.read_text().splitlines()[-20:]), flush=True)
        raise
    finally:
        heartbeat_stop_event.set()
        heartbeat_worker_thread.join(timeout=1)
