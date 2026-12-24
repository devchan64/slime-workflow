"""게임 렌더 크기를 검수 빌드 시 읽어 출처가 있는 정적 사본으로 전달한다."""
import hashlib
import math
import yaml
from workflow.renderer_release import validate_manifest
import json
from pathlib import Path


WORKFLOW_REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def load_game_city_export_sources():
    """렌더 상수 계산은 맵 본문·DB 조회에 의존하지 않는다."""
    from workflow.common.map_asset_sources import MAP_SOURCE_BLOCK_HEIGHT
    return MAP_SOURCE_BLOCK_HEIGHT, []



def load_game_render_metrics(frontend_repository_path=None):
    # 이전 호출자의 인자는 호환용이다. 배포한 엔진의 치수만 사용한다.
    metrics_source_path = WORKFLOW_REPOSITORY_ROOT / 'gui/ui/map/vendor/field-renderer/manifest.yaml'
    raw = metrics_source_path.read_bytes()
    manifest = yaml.safe_load(raw)
    validate_manifest('field', manifest)

    def metric(name):
        value = manifest['metrics'][name]
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError(f'렌더 치수 오류: {name}')
        return float(value)

    required_metric_names = {'defaultZoom':'MAP_DEFAULT_ZOOM','tileWidth':'MAP_TILE_WIDTH','tileHeight':'MAP_TILE_HEIGHT','townTileWidth':'TOWN_TILE_WIDTH','townTileHeight':'TOWN_TILE_HEIGHT','characterHeight':'HUMAN_BODY_HEIGHT','elevationHeight':'MAP_ELEVATION_HEIGHT','baseThickness':'MAP_BASE_THICKNESS'}
    current_metric_values = {key:metric(name) for key,name in required_metric_names.items()}
    game_block_height, game_source_records = load_game_city_export_sources()
    # 원장의 블록 높이를 공용 건물 렌더 높이로 정규화한다.
    review_block_height = metric('BUILDING_RENDER_BLOCK_HEIGHT')
    if review_block_height <= 0 or game_block_height <= 0:
        raise ValueError('게임 또는 검수 블록 높이는 양수여야 합니다.')
    current_metric_values['wallHeight'] = review_block_height
    current_metric_values['canopyHeight'] = review_block_height
    if any(value <= 0 for value in current_metric_values.values()):
        raise ValueError('게임 렌더 크기는 양수여야 합니다.')
    current_metric_values['restHeightRatio'] = metric('HUMAN_REST_HEIGHT_RATIO')
    current_metric_values['sources'] = [{
        'path': metrics_source_path.relative_to(WORKFLOW_REPOSITORY_ROOT).as_posix(),
        'sha256': hashlib.sha256(raw).hexdigest(),
    }]
    current_metric_values['sources'].extend(game_source_records)
    return current_metric_values


def load_adopted_render_options():
    """채택된 렌더러 공개 API에서 필드 렌더 크기를 조회한다."""
    import subprocess
    current_profile_path = WORKFLOW_REPOSITORY_ROOT / 'gui/ui/map/vendor/field-renderer/game-render-profile.mjs'
    current_script_text = "import {resolveMapRenderOptions} from " + json.dumps(current_profile_path.as_uri()) + "; console.log(JSON.stringify(resolveMapRenderOptions({safeTown:false})));"
    current_process_result = subprocess.run(['node', '--input-type=module', '-e', current_script_text], check=True, capture_output=True, text=True, timeout=10)
    current_option_values = json.loads(current_process_result.stdout)
    for current_option_name in ('tileWidth', 'tileHeight', 'billboardScale'):
        if not isinstance(current_option_values.get(current_option_name), (int, float)) or current_option_values[current_option_name] <= 0:
            raise ValueError('채택 렌더 크기 오류: ' + current_option_name)
    return current_option_values
