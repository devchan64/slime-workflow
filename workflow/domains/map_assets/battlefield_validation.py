"""전투필드 후보와 세대별 빌보드 속성을 게임 서버 규칙으로 대조한다."""
from workflow.domains.map_assets.source_contract import SPRITE_PROPERTIES_PATH
from hashlib import sha256
import json
import os
from pathlib import Path
from urllib.parse import quote

from workflow.domains.map_assets.database_contract import CONTENT_STATUS_PATH
from workflow.domains.map_assets.database_client import execute_content_api_request
from workflow.maintenance.sync_billboard_catalog import load_unique_yaml_document


def resolve_battlefield_validation_connection():
    """워크플로 화면과 같은 명시적 게임 콘텐츠 연결을 사용한다."""
    current_game_origin = os.environ.get('SLIME_GAME_CONTENT_ORIGIN')
    current_game_secret = os.environ.get('SLIME_GAME_CONTENT_SECRET_FILE')
    if not current_game_origin and not current_game_secret:
        from workflow.common.content_launch_config import DEFAULT_CONTENT_CONFIG_PATH, read_content_launch_environment
        current_config_path = Path(os.environ.get('SLIME_CONTENT_CONFIG_FILE') or DEFAULT_CONTENT_CONFIG_PATH)
        if current_config_path.is_file():
            current_launch_environment = read_content_launch_environment(current_config_path)
            current_game_origin = current_launch_environment.get('SLIME_GAME_CONTENT_ORIGIN')
            current_game_secret = current_launch_environment.get('SLIME_GAME_CONTENT_SECRET_FILE')
    if not current_game_origin or not current_game_secret:
        raise ValueError('전투필드 저장에는 게임 콘텐츠 API 주소와 인증 파일이 필요합니다.')
    return current_game_origin, current_game_secret


def validate_battlefield_candidate_sources(current_asset_root, current_document_record, current_expected_generation,
                                           current_game_origin, current_game_secret):
    """DB·파일·서버가 같은 속성을 읽을 때만 검증 결과를 반환한다."""
    current_property_path = Path(current_asset_root) / SPRITE_PROPERTIES_PATH
    current_property_bytes = current_property_path.read_bytes()
    current_property_document = load_unique_yaml_document(current_property_path)
    if current_property_path.read_bytes() != current_property_bytes:
        raise ValueError('공용 빌보드 속성이 조회 중 변경되었습니다.')
    current_property_catalog = current_property_document['data']
    current_texture_keys = {current_object.get('textureKey') for current_object in current_document_record['data'].get('objects', [])}
    if any(not isinstance(current_key, str) or not current_key for current_key in current_texture_keys):
        raise ValueError('전투필드 빌보드 ID가 필요합니다.')
    for current_texture_key in sorted(current_texture_keys):
        current_asset_record = execute_content_api_request('GET', '/internal/v1/content/billboards/' + quote(current_texture_key, safe=''))
        if (current_asset_record.get('assetId') != current_texture_key or current_asset_record.get('retired') is not False
                or current_asset_record.get('properties') != current_property_catalog.get(current_texture_key)):
            raise ValueError('DB와 맵 원본의 빌보드 속성이 다릅니다: ' + current_texture_key)
    current_property_hash = sha256(json.dumps(current_property_catalog, ensure_ascii=False, sort_keys=True,
        separators=(',', ':'), allow_nan=False).encode()).hexdigest()
    current_validation_result = execute_content_api_request('POST', '/internal/v1/content/battlefields/validate',
        {'document': current_document_record, 'propertiesSha256': current_property_hash},
        current_service_origin_override=current_game_origin, current_service_secret_override=current_game_secret)
    if current_validation_result != {'valid': True, 'propertiesSha256': current_property_hash}:
        raise ValueError('게임 서버의 전투필드 검증 응답 오류')
    if current_property_path.read_bytes() != current_property_bytes:
        raise ValueError('전투필드 검증 중 공용 빌보드 속성이 변경되었습니다.')
    current_service_status = execute_content_api_request('GET', CONTENT_STATUS_PATH)
    if current_service_status.get('generation') != current_expected_generation:
        raise ValueError('전투필드 검증 중 에셋 DB 세대가 변경되었습니다.')
    return current_property_bytes
