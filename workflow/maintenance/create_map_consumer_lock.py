"""등록된 맵 원본을 검증해 새 소비자 잠금 파일을 만든다."""
from workflow.common.asset_registrations import RegistrationEdit
import argparse
import hashlib
from pathlib import Path

import yaml

from workflow.common.map_tile_assets import load_registered_tiles


def build_registered_map_lock(current_asset_root):
    current_asset_root = Path(current_asset_root).resolve()
    current_registry_path = RegistrationEdit.open(current_asset_root)
    if current_registry_path.is_symlink():
        raise ValueError('에셋 등록부에 심볼릭 링크를 사용할 수 없습니다.')
    current_registry_bytes = current_registry_path.read_bytes()
    current_asset_root, current_asset_records = load_registered_tiles(current_asset_root)
    if current_registry_path.read_bytes() != current_registry_bytes:
        raise ValueError('잠금 생성 중 등록부가 변경됐습니다.')
    current_map_root = current_asset_root / 'assets/maps'
    if current_map_root.is_symlink() or not current_map_root.is_dir():
        raise ValueError('맵 원본 경로를 확인할 수 없습니다.')
    current_registered_maps = {current_path: current_record for current_path, current_record in current_asset_records.items()
                               if current_path.startswith('assets/maps/') and current_path.endswith('.yaml')}
    current_source_paths = list(current_map_root.rglob('*.yaml'))
    if not current_registered_maps or {current_path.relative_to(current_asset_root).as_posix() for current_path in current_source_paths} != set(current_registered_maps):
        raise ValueError('맵 파일과 등록부의 경로 집합이 다릅니다.')
    current_lock_files = []
    for current_source_path in sorted(current_source_paths):
        current_relative_path = current_source_path.relative_to(current_asset_root).as_posix()
        if (current_source_path.is_symlink() or not current_source_path.is_file()
                or not current_source_path.resolve().is_relative_to(current_map_root.resolve())):
            raise ValueError('맵 원본 경로 오류: ' + current_relative_path)
        current_source_digest = hashlib.sha256(current_source_path.read_bytes()).hexdigest()
        if current_source_digest != current_registered_maps[current_relative_path]['sha256']:
            raise ValueError('맵 원본과 등록부 해시 불일치: ' + current_relative_path)
        current_lock_files.append({'path': current_relative_path, 'sha256': current_source_digest})
    if current_registry_path.read_bytes() != current_registry_bytes:
        raise ValueError('잠금 생성 중 등록부가 변경됐습니다.')
    return {'schema_version': 1, 'repository': 'slime-assets', 'files': current_lock_files}


def create_registered_map_lock(current_asset_root, current_output_path):
    current_lock_record = build_registered_map_lock(current_asset_root)
    # 기존 소비자의 잠금은 덮어쓰지 않는다. 갱신은 해당 소비자의 발행 절차가 담당한다.
    with Path(current_output_path).open('x', encoding='utf-8') as current_output_stream:
        yaml.safe_dump(current_lock_record, current_output_stream, allow_unicode=True, sort_keys=False)


if __name__ == '__main__':
    current_argument_parser = argparse.ArgumentParser(description=__doc__)
    current_argument_parser.add_argument('--asset-root', type=Path, required=True)
    current_argument_parser.add_argument('--output', type=Path, required=True)
    current_arguments = current_argument_parser.parse_args()
    create_registered_map_lock(current_arguments.asset_root, current_arguments.output)
