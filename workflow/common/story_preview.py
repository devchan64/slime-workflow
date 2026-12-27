"""워크플로 화면과 게임 콘텐츠 API의 고정된 스토리 검수 경로만 연결한다."""
import base64
import hashlib
import json
import os
import re
from pathlib import Path

import yaml

from workflow.common.content_launch_config import DEFAULT_CONTENT_CONFIG_PATH, read_content_launch_environment
from workflow.common.story_episode import GAME_RELEASE, MAIN_SUFFIX, STORY_PREFIX
from workflow.common.story_revision_preview import RevisionPreviewError, preview_with_revision
from workflow.domains.map_assets.database_client import execute_content_api_request


WORKSPACE = Path(__file__).resolve().parents[3]
STORY_IMAGES = Path('assets/story/illustrations/garam')
STORY_CATALOG = Path('ledger/catalog')
ASSET_ROOT_ENV = 'SLIME_ASSETS_ROOT'
STORY_ID_PREFIX = 'image.backend.story.'
WEBP_SUFFIX = '.webp'


def published_image(asset: str) -> bytes | None:
    """배포된 main은 편집 DB의 구버전 대신 등록·발행·실물 해시가 모두 일치하는 파일만 제공한다."""
    match = re.fullmatch(STORY_PREFIX + r'(ep[0-9]{2})-art-[0-9]{3}' + MAIN_SUFFIX, asset)
    if not match:
        return None
    root = Path(os.environ.get(ASSET_ROOT_ENV, WORKSPACE / 'slime-assets')).resolve()
    release = root.parent / GAME_RELEASE
    if not release.is_file():
        return None
    entry = json.loads(release.read_bytes())['assets'].get(asset)
    if entry is None:
        return None
    path = Path(entry['path'])
    image = (root / path).resolve()
    if (path.parent.parent != STORY_IMAGES or path.name != asset + WEBP_SUFFIX
            or not image.is_relative_to(root / STORY_IMAGES) or image != root / path):
        raise ValueError('발행 삽화 경로를 확인하세요.')
    base, version = asset.rsplit('-', 1)
    episode = match.group(1)
    catalog = root / STORY_CATALOG / f'story-garam-{episode}.yaml'
    loader = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)
    registrations = yaml.load(catalog.read_bytes(), Loader=loader)['registrations']
    hashes = [item['sha256'] for item in registrations
              if item['managementId'] == STORY_ID_PREFIX + base and item['version'] == version
              and item['path'] == entry['path']]
    if hashes != [entry['sha256']]:
        raise ValueError('발행 삽화와 등록 원장이 다릅니다.')
    body = image.read_bytes()
    if hashlib.sha256(body).hexdigest() != entry['sha256']:
        raise ValueError('발행 삽화와 이미지 파일 해시가 다릅니다.')
    return body


def game_content_options():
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
    return current_service_options


def request_story_preview(*, payload=None, asset=None):
    current_service_options = game_content_options()
    if asset is not None:
        if not re.fullmatch(r'[a-z0-9-]{1,100}', asset):
            raise ValueError('삽화 식별자를 확인하세요.')
        try:
            published = published_image(asset)
        except (KeyError, TypeError, yaml.YAMLError) as error:
            raise ValueError('발행 삽화 등록 형식을 확인하세요.') from error
        if published is not None:
            return published
        current_asset_data = execute_content_api_request('GET', '/internal/v1/content/story/image/' + asset,
                                                         **current_service_options)
        return base64.b64decode(current_asset_data['image'], validate=True)
    if not isinstance(payload, dict):
        raise ValueError('대본 검수 요청 형식을 확인하세요.')

    def render(request):
        return execute_content_api_request('POST', '/internal/v1/content/story/preview', request, **current_service_options)

    return preview_with_revision(payload, render)



def resolve_story_music(current_music_id):
    """워크플로는 등록된 반주만 제공하며 요청자가 파일 경로를 정하지 않는다."""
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
    from workflow.domains.map_assets.database_client import ContentAPIError

    if isinstance(problem, RevisionPreviewError):
        return str(problem)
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


def reject_dialogue_folder(current_record_identifier):
    raise ValueError('대사 리비전은 DEV 콘텐츠 API에서 관리합니다.')


def handle_dialogue_workspace(current_gateway_request):
    from workflow.common.management_transport import send_management_json_response
    from workflow.domains.map_assets.database_client import ContentAPIError

    if current_gateway_request.path != '/story-editor/dialogue-workspace' or not hasattr(
            current_gateway_request, 'management_command_payload'):
        return False
    current_editor_payload = current_gateway_request.management_command_payload
    if (int(current_gateway_request.headers['Content-Length']) > 500000
            or current_editor_payload.get('action') not in ('open','save','import','export')
            or current_editor_payload.get('kind') not in ('registered','preview','rehearsal')
            or not re.fullmatch(r'CS-GARAM-SC[0-9]{4}', str(current_editor_payload.get('sceneId','')))):
        raise ValueError('대사 장면과 요청 형식을 확인하세요. 최대 500KB까지 전송할 수 있습니다.')
    try:
        current_workspace_result = execute_content_api_request(
            'POST', '/internal/v1/content/story/workspace', current_editor_payload, **game_content_options())
    except ContentAPIError as current_service_error:
        if current_service_error.status in (409,422):
            current_editor_message = ('다른 변경과 충돌했습니다. 편집 중인 내용을 보관하고 DEV DB를 다시 불러오세요.'
                                      if current_service_error.status == 409 else
                                      story_validation_message(current_service_error) or '대사 입력과 원장 상태를 확인하세요.')
            return send_management_json_response(current_gateway_request,current_service_error.status,
                                                 {'error':current_editor_message})
        raise ValueError('DEV 콘텐츠 API 응답 오류입니다. 편집 서비스 상태를 확인하세요.') from current_service_error
    except (OSError, RuntimeError, ValueError) as current_transport_error:
        raise ValueError('DEV 콘텐츠 API에 연결하지 못했습니다. 연결 설정을 확인하세요.') from current_transport_error
    return send_management_json_response(current_gateway_request,200,current_workspace_result)
