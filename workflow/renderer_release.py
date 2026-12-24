"""게임 원본 없이 채택된 엔진 렌더러 한 쌍을 검증하고 복원한다."""
import argparse
import hashlib
import re
from pathlib import Path
from tempfile import NamedTemporaryFile

import yaml

ROOT = Path(__file__).resolve().parents[1]
VENDORS = {
    'field': ROOT / 'gui/ui/map/vendor/field-renderer',
    'battle': ROOT / 'gui/ui/battle/vendor/battle-renderer',
}
FILES = {
    'field': {'field-renderer.mjs', 'town-renderer.mjs', 'game-render-profile.mjs', 'phaser.mjs', 'LICENSE.phaser.md'},
    'battle': {'battle-renderer.mjs'},
}


def validate_manifest(kind, manifest):
    if (manifest.get('package') != f'@slime/{kind}-renderer'
            or manifest.get('source_repository') != 'slime-engine'
            or manifest.get('source_path') != f'src/{kind}'
            or manifest.get('adapter_repository') != 'slime-frontend'
            or manifest.get('adapter_path') != f'packages/{kind}-renderer'
            or any(not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', manifest.get(key, ''))
                   for key in ('version', 'engine_version'))
            or set(manifest.get('files', {})) != FILES[kind]):
        raise ValueError(f'{kind} 렌더러 배포 manifest 오류')


def read_bundle(kind, source, vendor):
    expected = yaml.safe_load((vendor / 'manifest.yaml').read_bytes())
    manifest = yaml.safe_load((source / 'manifest.yaml').read_bytes())
    if manifest != expected:
        raise ValueError('배포 manifest가 채택된 버전·해시와 일치하지 않습니다.')
    validate_manifest(kind, manifest)
    payload = {}
    for name, digest in manifest['files'].items():
        data = (source / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('배포 파일 해시 불일치: ' + name)
        payload[vendor / name] = data
    return payload


def replace_file(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            temporary.chmod(0o644)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


def install_release(root):
    staged = {}
    versions = set()
    for kind, vendor in VENDORS.items():
        manifest = yaml.safe_load((vendor / 'manifest.yaml').read_bytes())
        validate_manifest(kind, manifest)
        versions.add(manifest['engine_version'])
        source = root / f'{kind}-renderer' / manifest['version']
        staged.update(read_bundle(kind, source, vendor))
    if len(versions) != 1:
        raise ValueError('필드·전투 엔진 버전 불일치')
    originals = {}
    try:
        for path, data in staged.items():
            previous = path.read_bytes() if path.exists() else None
            if previous != data:
                replace_file(path, data)
                originals[path] = previous
        for kind, vendor in VENDORS.items():
            read_bundle(kind, vendor, vendor)
    except BaseException:
        for path, previous in originals.items():
            if path.exists() and path.read_bytes() == staged[path]:
                if previous is None:
                    path.unlink()
                else:
                    replace_file(path, previous)
        raise
    print('엔진 렌더러 검증 완료', versions.pop())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    install_release(parser.parse_args().source)
