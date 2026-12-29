"""맵 소비자가 사용하는 잠금 파일을 공식 기본값 또는 명시적 설정으로 찾는다."""
import os
from pathlib import Path

MAP_LOCK_ENV = 'SLIME_MAP_CONSUMER_LOCK'


def resolve_map_consumer_lock(current_asset_root):
    current_configured_path = os.environ.get(MAP_LOCK_ENV)
    if current_configured_path is not None:
        current_lock_path = Path(current_configured_path)
        if not current_configured_path or not current_lock_path.is_absolute():
            raise ValueError('SLIME_MAP_CONSUMER_LOCK은 절대 경로여야 합니다.')
        return current_lock_path
    return Path(current_asset_root).parent / 'slime-server/map-data.lock.yaml'
