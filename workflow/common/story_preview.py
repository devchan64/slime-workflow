"""관리 화면과 게임 콘텐츠 API의 고정된 스토리 검수 경로만 연결한다."""
import base64
import os
import re

from workflow.common.content_launch_config import DEFAULT_CONTENT_CONFIG_PATH, read_content_launch_environment
from workflow.domains.map_assets.database_client import execute_content_api_request


def request_story_preview(*, payload=None, asset=None):
    current_game_environment = os.environ
    if not current_game_environment.get('SLIME_GAME_CONTENT_ORIGIN'):
        current_game_environment = read_content_launch_environment(
            os.environ.get('SLIME_CONTENT_CONFIG_FILE') or DEFAULT_CONTENT_CONFIG_PATH)
    current_game_origin = current_game_environment.get('SLIME_GAME_CONTENT_ORIGIN')
    current_game_secret = current_game_environment.get('SLIME_GAME_CONTENT_SECRET_FILE')
    if not current_game_origin or not current_game_secret:
        raise ValueError('게임 콘텐츠 API 연결 설정이 필요합니다.')
    current_service_options = dict(current_service_origin_override=current_game_origin,
                                   current_service_secret_override=current_game_secret)
    if asset is not None:
        if not re.fullmatch(r'[a-z0-9-]{1,100}', asset):
            raise ValueError('삽화 식별자를 확인하세요.')
        current_asset_data = execute_content_api_request('GET', '/internal/v1/content/story/image/' + asset,
                                                         **current_service_options)
        return base64.b64decode(current_asset_data['image'], validate=True)
    if not isinstance(payload, dict):
        raise ValueError('대본 검수 요청 형식을 확인하세요.')
    return execute_content_api_request('POST', '/internal/v1/content/story/preview', payload, **current_service_options)
