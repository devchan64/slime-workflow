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



def resolve_story_music(current_music_id):
    """관리도구는 등록된 반주만 제공하며 요청자가 파일 경로를 정하지 않는다."""
    import hashlib
    from pathlib import Path
    import yaml
    from workflow.common.map_tile_assets import DEFAULT_ASSET_REPOSITORY, UniqueAssetYamlLoader

    if not re.fullmatch(r'[a-z0-9-]{1,100}', current_music_id):
        raise ValueError('배경음 식별자를 확인하세요.')
    current_asset_root = Path(os.environ.get('SLIME_ASSETS_ROOT', DEFAULT_ASSET_REPOSITORY)).resolve()
    current_music_root = current_asset_root / 'assets/audio'
    current_music_catalog = yaml.load((current_music_root / 'map-bgm.yaml').read_bytes(), Loader=UniqueAssetYamlLoader)
    current_track_data = current_music_catalog['maps'][current_music_id]['instrumental']
    current_audio_path = (current_asset_root / current_track_data['path']).resolve()
    if (not current_audio_path.is_relative_to(current_music_root / 'bgm' / current_music_id)
            or current_audio_path.suffix != '.mp3'
            or hashlib.sha256(current_audio_path.read_bytes()).hexdigest() != current_track_data['sha256']):
        raise ValueError('등록 음원과 파일이 다릅니다.')
    return current_audio_path


def story_validation_message(problem):
    """콘텐츠 API의 대본 검증 상세만 전달한다. 전송 오류·파일 경로는 보내지 않는다."""
    import json
    from workflow.domains.map_assets.database_client import ContentAPIError

    if not isinstance(problem, ContentAPIError) or problem.status != 422:
        return None
    try:
        body = json.loads(problem.body)
    except (ValueError, RecursionError):
        return None
    detail = body.get('detail') if isinstance(body, dict) else None
    if not isinstance(detail, str) or re.search(r'(?<!\w)/(?:[\w.-]+/)+|https?://|Traceback|Bearer\s', detail, re.I):
        return None
    return detail[:600]
