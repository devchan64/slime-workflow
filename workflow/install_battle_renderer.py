"""채택한 프론트엔드 전투 렌더러 배포본을 해시 검증 후 설치한다."""
import argparse
import hashlib
import shutil
from pathlib import Path

import yaml

RENDERER_VENDOR_DIRECTORY = Path(__file__).resolve().parents[1] / 'gui/ui/battle/vendor/battle-renderer'
RENDERER_EXPECTED_FILES = {'battle-renderer.mjs'}


def install_renderer_bundle(current_source_directory):
    current_expected_manifest = yaml.safe_load((RENDERER_VENDOR_DIRECTORY / 'manifest.yaml').read_text())
    current_source_manifest = yaml.safe_load((current_source_directory / 'manifest.yaml').read_text())
    if current_source_manifest != current_expected_manifest:
        raise ValueError('배포 manifest가 채택된 버전·해시와 일치하지 않습니다.')
    if (current_source_manifest.get('package') != '@slime/battle-renderer'
            or current_source_manifest.get('source_repository') != 'slime-frontend'
            or set(current_source_manifest.get('files', {})) != RENDERER_EXPECTED_FILES):
        raise ValueError('전투 렌더러 배포 manifest가 올바르지 않습니다.')
    for current_file_name, current_expected_hash in current_source_manifest['files'].items():
        current_source_path = current_source_directory / current_file_name
        if hashlib.sha256(current_source_path.read_bytes()).hexdigest() != current_expected_hash:
            raise ValueError('전투 렌더러 해시 불일치: ' + current_file_name)
    for current_file_name in current_source_manifest['files']:
        shutil.copy2(current_source_directory / current_file_name, RENDERER_VENDOR_DIRECTORY / current_file_name)
    print('전투 렌더러 설치 완료:', current_source_manifest['version'])


if __name__ == '__main__':
    current_parser = argparse.ArgumentParser(description=__doc__)
    current_parser.add_argument('--source', type=Path, required=True)
    install_renderer_bundle(current_parser.parse_args().source.resolve())
