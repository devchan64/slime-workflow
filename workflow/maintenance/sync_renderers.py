"""등록 완료 후 잠금 좌표맵과 두 관리도구 렌더러를 함께 동기화한다."""
import argparse
import hashlib
import json
import os
import re
import subprocess
from contextlib import contextmanager
from pathlib import Path
from tempfile import NamedTemporaryFile

import yaml

from workflow import install_battle_renderer, install_field_renderer
from workflow.common.actor_ledger import read_asset_bytes
from workflow.common.asset_registrations import SERVICE_ROOT
from workflow.domains.character_animation.sprite_sheet_editor import hold_sprite_asset_update_lock

RENDERERS = {
    'field': (install_field_renderer, 'town-renderer.mjs'),
    'battle': (install_battle_renderer, 'battle-renderer.mjs'),
}


def snapshot(frontend):
    return {path: hashlib.sha256(path.read_bytes()).digest() for path in (
        SERVICE_ROOT / 'ledger/manifest.yaml', frontend / 'sprite-assets.lock.yaml',
        frontend / 'actor-ledger.lock.yaml',
    )}


def read_sheets(frontend):
    sheets = {}
    for entry in yaml.safe_load((frontend / 'sprite-assets.lock.yaml').read_bytes())['files']:
        source = entry['source_path']
        if not source.endswith('.animation.json'):
            continue
        path = (SERVICE_ROOT / source).resolve()
        if not path.is_relative_to(SERVICE_ROOT / 'assets') or source in sheets:
            raise ValueError(f'좌표맵 경로 오류 또는 중복 {source}')
        raw = read_asset_bytes(path)
        if hashlib.sha256(raw).hexdigest() != entry['sha256']:
            raise ValueError(f'좌표맵 해시 불일치 {source}')
        sheets[source] = json.loads(raw)
        if sheets[source].get('version') not in ('main', 'v1'):
            raise ValueError(f'확정본 버전 오류 {source}')
    if not sheets:
        raise ValueError('잠금 좌표맵이 없습니다.')
    return sheets


def inspect_bundle(name, directory, version, sheets, *, installed=False):
    installer, module = RENDERERS[name]
    manifest = yaml.safe_load((directory / 'manifest.yaml').read_bytes())
    if (manifest['package'] != f'@slime/{name}-renderer' or manifest['version'] != version
            or manifest['source_repository'] != 'slime-frontend'
            or manifest['source_path'] != f'packages/{name}-renderer'
            or set(manifest['files']) != installer.RENDERER_EXPECTED_FILES):
        raise ValueError(f'{name} 패키지·매니페스트 불일치')
    payload = {}
    for filename, digest in manifest['files'].items():
        path = directory / filename
        if installed and not path.exists():
            continue
        payload[filename] = path.read_bytes()
        if hashlib.sha256(payload[filename]).hexdigest() != digest:
            raise ValueError(f'배포 파일 해시 불일치 {path}')
    if len(payload) != len(manifest['files']):
        return None, payload
    text = payload[module].decode()
    marker = 'var sheets = '
    embedded, _ = json.JSONDecoder().raw_decode(text, text.index(marker) + len(marker))
    changed = sorted(key for key in sheets.keys() | embedded.keys() if sheets.get(key) != embedded.get(key))
    return changed, payload


def replace_bytes(path, data):
    with NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(data)
            stream.flush()
            temporary.chmod(path.stat().st_mode if path.exists() else 0o644)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)


@contextmanager
def reversible_writes():
    originals = {}
    written = {}

    def write(path, data):
        previous = path.read_bytes() if path.exists() else None
        if previous == data:
            return
        originals.setdefault(path, previous)
        replace_bytes(path, data)
        written[path] = data

    try:
        yield write
    except BaseException:
        for path, previous in reversed(originals.items()):
            if path not in written or not path.exists() or path.read_bytes() != written[path]:
                continue  # 동시 편집은 보존한다.
            if previous is None:
                path.unlink()
            else:
                replace_bytes(path, previous)
        raise


def bump_package(package, old, write):
    major, minor, patch = old.split('.')
    new = f'{major}.{minor}.{int(patch) + 1}'
    changes = [(package / 'package.json', f'"version": "{old}"', f'"version": "{new}"')]
    if package.name == 'field-renderer':
        changes.extend([
            (package / 'field-renderer.mjs', f"FIELD_RENDERER_VERSION = '{old}'", f"FIELD_RENDERER_VERSION = '{new}'"),
            (package / 'README.md', old, new),
        ])
    for path, before, after in changes:
        text = path.read_text()
        if before not in text:
            raise ValueError(f'패키지 버전 표기 확인 필요 {path}')
        write(path, text.replace(before, after).encode())
    return new


def synchronize(frontend, apply=False):
    initial = snapshot(frontend)
    sheets = read_sheets(frontend)
    versions = {}
    missing = set()
    stale = False
    for name, (installer, _) in RENDERERS.items():
        package = frontend / f'packages/{name}-renderer'
        version = json.loads((package / 'package.json').read_bytes())['version']
        if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version):
            raise ValueError(f'패키지 버전 오류 {version}')
        versions[name] = version
        changes, _ = inspect_bundle(name, installer.RENDERER_VENDOR_DIRECTORY, version, sheets, installed=True)
        if changes is None:
            missing.add(name)
            print(f'{name} 로컬 배포 파일 없음')
        elif changes:
            stale = True
            print(f'{name} 좌표맵 차이 {len(changes)}건', *changes, sep='\n')
    if snapshot(frontend) != initial:
        raise ValueError('검사 중 원장 또는 잠금 파일 변경')
    if not stale and not missing:
        print(f'두 렌더러 각각 {len(sheets)}건 일치, 빌드 생략')
        return
    if not apply:
        raise ValueError('렌더러 갱신 필요. ./scripts/check-asset-versions.sh --sync-renderers 실행')

    with reversible_writes() as write:
        # 새 복제본에서는 우선 고정 버전 그대로 복원한다.
        for bump in ([True] if stale else [False, True]):
            staged = {}
            for name, (installer, _) in RENDERERS.items():
                if not bump and name not in missing:
                    continue
                if bump:
                    versions[name] = bump_package(frontend / f'packages/{name}-renderer', versions[name], write)
                subprocess.run(['npm', 'run', f'build:{name}-renderer'], cwd=frontend, check=True)
                directory = frontend / f'.tmp/{name}-renderer' / versions[name]
                changes, files = inspect_bundle(name, directory, versions[name], sheets)
                if changes:
                    raise ValueError(f'{name} 빌드 좌표맵 불일치 {changes}')
                vendor = installer.RENDERER_VENDOR_DIRECTORY
                manifest = (directory / 'manifest.yaml').read_bytes()
                if not bump and yaml.safe_load(manifest) != yaml.safe_load((vendor / 'manifest.yaml').read_bytes()):
                    break
                staged[vendor] = {**files, 'manifest.yaml': manifest}
            else:
                break
        if snapshot(frontend) != initial or read_sheets(frontend) != sheets:
            raise ValueError('빌드 중 원장 또는 잠금 파일 변경')
        for vendor, files in staged.items():
            for filename, data in files.items():
                write(vendor / filename, data)
        for name, (installer, _) in RENDERERS.items():
            package = frontend / f'packages/{name}-renderer/package.json'
            if json.loads(package.read_bytes())['version'] != versions[name]:
                raise ValueError(f'{name} 빌드 중 패키지 버전 변경')
            changes, _ = inspect_bundle(name, installer.RENDERER_VENDOR_DIRECTORY, versions[name], sheets)
            if changes:
                raise ValueError(f'{name} 설치 검증 실패 {changes}')
        if snapshot(frontend) != initial:
            raise ValueError('설치 중 원장 또는 잠금 파일 변경')
        print(f'설치 완료 {versions}, 좌표맵 각 {len(sheets)}건')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    frontend = Path(os.environ.get('FRONTEND_REPOSITORY_PATH', SERVICE_ROOT.parent / 'slime-frontend')).resolve()
    if args.apply:
        with hold_sprite_asset_update_lock():
            synchronize(frontend, True)
    else:
        synchronize(frontend)


if __name__ == '__main__':
    main()
