"""맵·타일 원본의 제한된 읽기 전용 HTTP 제공 계약."""
import json
import mimetypes
import os
import re
from urllib.parse import unquote
from workflow.common.map_tile_assets import registry_read_scope, load_registered_tiles, resolve_registered_tile, resolve_registered_asset


FIELD_MAP_KIND = 'field'
RUNTIME_CATALOG = 'runtime-catalog'
UNASSIGNED_MAP = 'unassigned'
BATTLEFIELD_PREFIX = '/management/map-assets/battlefields/'
BATTLEFIELD_MAPS_PATH = '/management/map-assets/battlefield-maps'
UNASSIGNED_CATALOG_PATH = '/internal/v1/content/unassigned-battlefields'
MAP_CATALOG_QUERY = '/internal/v1/content/battlefields?'
CONTENT_ORIGIN_ENV = 'SLIME_GAME_CONTENT_ORIGIN'
CONTENT_SECRET_ENV = 'SLIME_GAME_CONTENT_SECRET_FILE'
CONTENT_CONFIG_ENV = 'SLIME_CONTENT_CONFIG_FILE'


@registry_read_scope()
def read_map_asset_response(request_path_value):
    current_request_path = unquote(request_path_value)
    if current_request_path.startswith('/management/map-assets/sprite-cards/'):
        from workflow.domains.character_animation import card_preview
        data = card_preview.read(current_request_path.removeprefix('/management/map-assets/sprite-cards/'))
        return data, 'image/gif' if data.startswith(b'GIF') else 'image/png'
    if current_request_path.startswith('/management/map-assets/sprite-thumbnails/'):
        from workflow.domains.character_animation.sprite_sheet_editor import sprite_sheet_thumbnail
        source, _, path = current_request_path.removeprefix('/management/map-assets/sprite-thumbnails/').partition('/')
        return sprite_sheet_thumbnail(source, path), 'image/png'
    if current_request_path.startswith('/management/map-assets/database-images/'):
        from workflow.domains.map_assets.database_images import read_database_published_image
        return read_database_published_image(current_request_path.removeprefix('/management/map-assets/database-images/'))
    if current_request_path == BATTLEFIELD_MAPS_PATH:
        from workflow.common.map_asset_sources import load_review_map_menu
        current_map_records = [current_map_record for current_map_record in load_review_map_menu()
                               if current_map_record['kind'] == FIELD_MAP_KIND]
        return json.dumps(current_map_records, ensure_ascii=False).encode(), 'application/json; charset=utf-8'
    if current_request_path.startswith(BATTLEFIELD_PREFIX):
        from urllib.parse import urlencode
        from workflow.domains.map_assets.database_client import execute_content_api_request
        current_map_identifier = current_request_path.removeprefix(BATTLEFIELD_PREFIX)
        if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', current_map_identifier):
            raise ValueError('전투필드 원본 맵 ID 오류')
        current_game_service_origin = os.environ.get(CONTENT_ORIGIN_ENV)
        current_game_service_secret = os.environ.get(CONTENT_SECRET_ENV)
        if not current_game_service_origin and not current_game_service_secret:
            # 기존 워크플로 GUI의 다른 설정을 갱신하지 않고 전투필드 조회에 필요한 연결만 다시 읽는다.
            from workflow.common.content_launch_config import DEFAULT_CONTENT_CONFIG_PATH, read_content_launch_environment
            current_connection_path = os.environ.get(CONTENT_CONFIG_ENV) or DEFAULT_CONTENT_CONFIG_PATH
            if os.path.isfile(current_connection_path):
                current_launch_environment = read_content_launch_environment(current_connection_path)
                current_game_service_origin = current_launch_environment.get(CONTENT_ORIGIN_ENV)
                current_game_service_secret = current_launch_environment.get(CONTENT_SECRET_ENV)
        if not current_game_service_origin or not current_game_service_secret:
            raise ValueError('게임 콘텐츠 API 주소와 인증 파일 설정이 필요합니다.')
        try:
            if current_map_identifier == UNASSIGNED_MAP:
                current_catalog_path = UNASSIGNED_CATALOG_PATH
            else:
                current_catalog_path = MAP_CATALOG_QUERY + urlencode({'map': current_map_identifier})
            current_battlefield_catalog = execute_content_api_request('GET', current_catalog_path,
                current_service_origin_override=current_game_service_origin,
                current_service_secret_override=current_game_service_secret)
        except (RuntimeError, OSError) as current_connection_error:
            raise ValueError('게임 콘텐츠 API에 연결할 수 없습니다. 서비스와 연결 설정을 확인하세요.') from current_connection_error
        if (current_battlefield_catalog.get('mapId') != current_map_identifier
                or current_battlefield_catalog.get('source') != RUNTIME_CATALOG
                or not isinstance(current_battlefield_catalog.get('fields'), list)
                or not current_battlefield_catalog['fields']):
            raise ValueError('서버 전투필드 카탈로그 응답 오류')
        return json.dumps(current_battlefield_catalog, ensure_ascii=False, allow_nan=False).encode(), 'application/json; charset=utf-8'
    if current_request_path == '/management/map-assets/world':
        from workflow.domains.world_map.catalog import load_world_review_catalog
        return json.dumps(load_world_review_catalog(),ensure_ascii=False).encode(),'application/json; charset=utf-8'
    if current_request_path.startswith('/management/map-assets/thumbnails/'):
        current_asset_name = current_request_path.removeprefix('/management/map-assets/thumbnails/')
        asset_path = 'assets/ui/world-map/thumbnails/'+current_asset_name
        current_asset_root,current_asset_records = load_registered_tiles(only_path=asset_path)
        current_asset_path,_ = resolve_registered_asset(asset_path,current_asset_root,current_asset_records,'assets/ui/world-map/thumbnails')
        if current_asset_path.suffix != '.png': raise ValueError('지원하지 않는 썸네일 형식')
        return current_asset_path.read_bytes(),'image/png'
    if current_request_path.startswith('/management/map-assets/billboards/'):
        current_asset_name = current_request_path.removeprefix('/management/map-assets/billboards/')
        asset_path = 'assets/billboards/'+current_asset_name
        current_asset_root,current_asset_records = load_registered_tiles(only_path=asset_path)
        current_asset_path,_ = resolve_registered_asset(asset_path,current_asset_root,current_asset_records,'assets/billboards')
        if current_asset_path.suffix != '.png': raise ValueError('지원하지 않는 빌보드 형식')
        return current_asset_path.read_bytes(),'image/png'
    if current_request_path == '/management/map-assets/textures':
        from workflow.build_block_map_review import load_current_texture_records
        return json.dumps(load_current_texture_records(),ensure_ascii=False).encode(),'application/json; charset=utf-8'
    if current_request_path.startswith('/management/map-assets/maps/'):
        from workflow.build_block_map_review import build_registered_map_review
        current_map_identifier = current_request_path.removeprefix('/management/map-assets/maps/')
        return json.dumps(build_registered_map_review(current_map_identifier),ensure_ascii=False).encode(),'application/json; charset=utf-8'
    if current_request_path.startswith('/management/map-assets/structures/'):
        current_asset_name = current_request_path.removeprefix('/management/map-assets/structures/')
        asset_path = 'assets/buildings/'+current_asset_name
        current_asset_root,current_asset_records = load_registered_tiles(only_path=asset_path)
        current_asset_path,_ = resolve_registered_asset(asset_path,current_asset_root,current_asset_records,'assets/buildings')
        if current_asset_path.suffix != '.png': raise ValueError('지원하지 않는 구조물 형식')
        return current_asset_path.read_bytes(),'image/png'
    if current_request_path.startswith('/management/map-assets/files/'):
        current_asset_relative = current_request_path.removeprefix('/management/map-assets/files/')
        current_asset_root,current_asset_records = load_registered_tiles(only_path=current_asset_relative)
        if current_asset_relative.startswith('assets/backgrounds/battle/'):
            current_asset_path,_ = resolve_registered_asset(current_asset_relative,current_asset_root,current_asset_records,'assets/backgrounds/battle')
        elif current_asset_relative.startswith('assets/sprites/effects/'):
            current_asset_path,_ = resolve_registered_asset(current_asset_relative,current_asset_root,current_asset_records,'assets/sprites/effects')
        else:
            current_asset_path,_ = resolve_registered_tile(current_asset_relative,current_asset_root,current_asset_records)
        current_content_type = mimetypes.guess_type(current_asset_path.name)[0]
        if current_content_type not in {'image/png','image/webp','image/jpeg'}: raise ValueError('지원하지 않는 타일 형식')
        return current_asset_path.read_bytes(),current_content_type
    raise ValueError('등록되지 않은 맵 에셋 경로')
