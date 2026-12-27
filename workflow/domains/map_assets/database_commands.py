"""콘텐츠 DB 시드·스냅샷의 공용 게이트웨이 명령."""
from pathlib import Path
from workflow.domains.map_assets.database_contract import (
    CONTENT_DATABASE_SEED_COMMAND, CONTENT_DATABASE_SNAPSHOT_COMMAND, CONTENT_DATABASE_STATUS_COMMAND,
    CONTENT_DATABASE_SYNC_COMMAND, CONTENT_SEED_PATH, CONTENT_STATUS_PATH, RETIRED_DATABASE_RESTORE,
)
from workflow.domains.map_assets.database_client import execute_content_api_request
from workflow.domains.map_assets.database_seed import build_billboard_database_seed, build_map_database_seed
from workflow.domains.map_assets.database_snapshot import execute_content_snapshot_cycle
from workflow.maintenance.sync_billboard_catalog import load_unique_yaml_document


EFFECT_CATALOG_PATH = 'assets/sprites/effects/catalog.yaml'


def build_content_seed_bundle(request):
    """세 종류의 원본을 모두 읽고 검증한 뒤에만 호출자가 한 번에 제출한다."""
    if not isinstance(request, dict) or set(request) != {'assetRoot', 'publicAssetPrefix'}:
        raise ValueError('assetRoot·publicAssetPrefix가 필요합니다.')
    root = request['assetRoot']
    return {
        'billboards': build_billboard_database_seed(root, request['publicAssetPrefix']),
        'maps': build_map_database_seed(root),
        'effects': load_unique_yaml_document(Path(root) / EFFECT_CATALOG_PATH)['effects'],
    }


def execute_content_database_command(current_command_name, current_request_payload):
    if current_command_name == RETIRED_DATABASE_RESTORE:
        raise ValueError('폐기된 파일 스냅샷 복구는 지원하지 않습니다. 에셋 원본과 현재 콘텐츠 DB 상태를 확인하세요.')
    if current_command_name == CONTENT_DATABASE_SEED_COMMAND:
        bundle = build_content_seed_bundle(current_request_payload)
        return execute_content_api_request('POST', CONTENT_SEED_PATH, bundle)
    if current_request_payload != {}:
        raise ValueError('이 명령은 빈 payload를 사용합니다.')
    if current_command_name == CONTENT_DATABASE_STATUS_COMMAND:
        return execute_content_api_request('GET', CONTENT_STATUS_PATH)
    if current_command_name in (CONTENT_DATABASE_SYNC_COMMAND, CONTENT_DATABASE_SNAPSHOT_COMMAND):
        return execute_content_snapshot_cycle(None)
    raise ValueError('지원하지 않는 콘텐츠 DB 명령')
