"""등록 완료 후 잠금 좌표맵과 두 관리도구 렌더러를 함께 동기화한다."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
from contextlib import contextmanager, nullcontext
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

import yaml

from workflow.maintenance import renderer_candidate as candidate
from workflow.renderer_release import (
    ADAPTERS, FIELD, FIELD_CONSTANT, FIELD_ENTRY, MANIFEST, PACKAGE, PHASER, RELEASE_LOCK,
    deploy_pair, release_inputs, release_record, unified, validate_manifest, verify_installed_engine,
)
from workflow import install_battle_renderer, install_field_renderer
from workflow.common.actor_ledger import read_asset_bytes
from workflow.common.asset_registrations import SERVICE_ROOT
from workflow.domains.character_animation.sprite_sheet_editor import hold_sprite_asset_update_lock

STAGING_ROOT = 'SLIME_RENDERER_STAGING_ROOT'
TEMP = '.tmp'
RELEASES = 'renderer-releases'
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
    validate_manifest(name, manifest)
    if manifest['version'] != version:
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


def current_deployment(frontend, vendors):
    paths = [frontend / ADAPTERS / RELEASE_LOCK]
    for kind, vendor in vendors.items():
        paths.extend(vendor / name for name in (*RENDERERS[kind][0].RENDERER_EXPECTED_FILES, MANIFEST))
    return {path: path.read_bytes() if path.exists() else None for path in paths}


def validate_adapter(frontend, kind, manifest, inputs):
    package = frontend / ADAPTERS / f'{kind}-renderer'
    adapter = json.loads((package / PACKAGE).read_bytes())
    if adapter['name'] != manifest['package'] or adapter['version'] != manifest['version']:
        raise ValueError(f'{kind} 패키지·매니페스트 불일치')
    if kind == FIELD:
        if adapter['peerDependencies'][PHASER] != inputs['phaser']:
            raise ValueError('필드 어댑터 Phaser 버전 불일치')
        if unified(inputs['engine_version']):
            entry = (package / FIELD_ENTRY).read_text()
            if candidate.FIELD_EXPORT not in entry or FIELD_CONSTANT in entry:
                raise ValueError('엔진의 필드 버전 재수출 필요')
        elif f"{FIELD_CONSTANT} = '{adapter['version']}'" not in (package / FIELD_ENTRY).read_text():
            raise ValueError('필드 어댑터 버전 상수 불일치')


def build_pair(frontend, stage, vendors, versions, inputs, sheets, restore, archive=None):
    """복원은 고정된 해시가 일치할 때만 허용한다. 새 버전은 항상 두 번들을 같이 빌드한다."""
    staged = {}
    for kind, vendor in vendors.items():
        relative = Path(f'{kind}-renderer') / versions[kind]
        directory = stage / relative
        if archive is not None:
            shutil.copytree(archive / relative, directory)
        else:
            subprocess.run(['npm', 'run', f'build:{kind}-renderer'], cwd=frontend, check=True,
                           env={**os.environ, STAGING_ROOT: str(stage)})
        changes, files = inspect_bundle(kind, directory, versions[kind], sheets)
        raw = (directory / MANIFEST).read_bytes()
        manifest = yaml.safe_load(raw)
        validate_adapter(frontend, kind, manifest, inputs)
        if manifest['engine_version'] != inputs['engine_version']:
            raise ValueError(f'{kind} 빌드 엔진 불일치')
        if kind == FIELD and manifest.get('engine') != f"Phaser {inputs['phaser']}":
            raise ValueError('빌드 Phaser 버전 불일치')
        if changes:
            raise ValueError(f'{kind} 빌드 좌표맵 불일치 {changes}')
        if restore and raw != (vendor / MANIFEST).read_bytes():
            raise ValueError(f'{kind} 고정 배포본과 빌드 결과 불일치. 새 배포는 --rebuild 사용')
        staged[kind] = (vendor, {**files, MANIFEST: raw})
    return staged


def verify_unused_version(releases, version):
    """과거 버전으로 복원한 뒤에도 보관된 번호를 새 배포에 재사용하지 않는다."""
    for record in releases.glob(f'*/{RELEASE_LOCK}'):
        if json.loads(record.read_bytes()).get('version') == version:
            raise ValueError(f'이미 보관한 배포 번호입니다. 엔진에서 새 버전을 선택하세요. {version}')


def synchronize(frontend, apply=False, *, rebuild=False):
    initial = snapshot(frontend)
    inputs = release_inputs(frontend)
    sheets = read_sheets(frontend)
    vendors = {kind: installer.RENDERER_VENDOR_DIRECTORY for kind, (installer, _) in RENDERERS.items()}
    before = current_deployment(frontend, vendors)
    lock = frontend / ADAPTERS / RELEASE_LOCK
    previous = json.loads(before[lock]) if before[lock] else None
    engine = candidate.engine_root(frontend)
    current = inputs['engine_version']
    if unified(current) and (not previous or previous.get('version') != current or inputs['surface_version'] != current):
        raise ValueError('공통 버전과 배포 잠금 또는 표면 버전 불일치')
    versions = {}
    missing = False
    if previous and previous['inputs']['engine_version'] == inputs['engine_version']:
        if previous['inputs']['engine_sha256'] != inputs['engine_sha256']:
            raise ValueError('동일 버전 엔진 압축 파일 변경. 새 엔진 버전이 필요합니다.')
    stale = rebuild or not previous or previous['inputs'] != inputs
    if engine.exists() and candidate.engine_changed(engine, frontend, current):
        stale = True
    print('대상 엔진', inputs['engine_version'], 'Phaser', inputs['phaser'])
    for kind, vendor in vendors.items():
        manifest = yaml.safe_load(before[vendor / MANIFEST])
        validate_manifest(kind, manifest)
        validate_adapter(frontend, kind, manifest, inputs)
        versions[kind] = manifest['version']
        changes, _ = inspect_bundle(kind, vendor, versions[kind], sheets, installed=True)
        print(kind, versions[kind], '엔진', manifest['engine_version'])
        if manifest['engine_version'] != current:
            if unified(current):
                raise ValueError(f'{kind} 채택본 엔진 불일치')
            stale = True
        if changes is None:
            missing = True
        elif changes:
            stale = True
            print(f'{kind} 좌표맵 차이 {len(changes)}건', *changes, sep='\n')
    if previous and previous['bundles'] != release_record(inputs, vendors)['bundles']:
        raise ValueError('채택 매니페스트와 렌더러 배포 잠금 불일치')
    if snapshot(frontend) != initial:
        raise ValueError('검사 중 원장 또는 잠금 파일 변경')
    if unified(current) and previous != release_record(previous['inputs'], vendors):
        raise ValueError('공통 버전 기록 불일치')
    if not stale and not missing:
        print(f'두 렌더러 각각 {len(sheets)}건 일치, 빌드 생략')
        return
    if not apply:
        raise ValueError('렌더러 갱신 필요. --apply로 일괄 빌드 및 설치')
    verify_installed_engine(frontend, current)
    releases = frontend / TEMP / RELEASES
    releases.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=releases) as temp:
        root = Path(temp)
        stage = root / RELEASES
        source = frontend
        pending = None
        if stale:
            original = candidate.source_snapshot(engine, frontend)
            version = candidate.next_version(candidate.package_version(engine), current)
            verify_unused_version(releases, version)
            pending = candidate.prepare_candidate(frontend, root, version)
            source = pending.game
            versions = dict.fromkeys(vendors, version)
        target = release_inputs(source)
        if stale and (target['engine_version'] != version or target['surface_version'] != version):
            raise ValueError('엔진 후보와 표면 어댑터 버전 불일치')
        archive = None
        if not stale:
            adopted = releases / hashlib.sha256(before[lock]).hexdigest()
            if adopted.is_dir():
                if (adopted / RELEASE_LOCK).read_bytes() != before[lock]:
                    raise ValueError('보관본의 배포 잠금 불일치')
                archive = adopted
        staged = build_pair(source, stage, vendors, versions, target, sheets, restore=not stale, archive=archive)
        if snapshot(frontend) != initial or read_sheets(frontend) != sheets or release_inputs(frontend) != inputs:
            raise ValueError('빌드 중 원장 또는 잠금 파일 변경')
        if stale and candidate.source_snapshot(engine, frontend) != original:
            raise ValueError('빌드 중 엔진 또는 게임 소스 변경')
        if current_deployment(frontend, vendors) != before:
            raise ValueError('빌드 중 배포본 변경')
        with reversible_writes() as write:
            adoption = pending.adopt(frontend, write) if pending else nullcontext()
            with adoption:
                deploy_pair(staged, write)
                for kind, vendor in vendors.items():
                    changes, _ = inspect_bundle(kind, vendor, versions[kind], sheets)
                    if changes:
                        raise ValueError(f'{kind} 설치 검증 실패 {changes}')
                record = release_record(target, vendors)
                encoded = (json.dumps(record, indent=2, sort_keys=True) + '\n').encode()
                write(lock, encoded)
                if snapshot(frontend) != initial or release_inputs(frontend) != target:
                    raise ValueError('설치 중 원장 또는 잠금 파일 변경')
                destination = releases / hashlib.sha256(encoded).hexdigest()
                (stage / RELEASE_LOCK).write_bytes(encoded)
                if destination.exists():
                    if candidate.fingerprint(stage, ['.']) != candidate.fingerprint(destination, ['.']):
                        raise ValueError('기존 배포 보관본 해시 불일치')
                else:
                    stage.rename(destination)
        print(f"설치 완료 {target['engine_version']}, 좌표맵 각 {len(sheets)}건, 배포 경로 {destination}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--rebuild', action='store_true', help='게임 입력 변경 시 엔진과 모든 렌더러의 공통 패치 버전 갱신')
    args = parser.parse_args()
    if args.rebuild and not args.apply:
        parser.error('--rebuild는 --apply와 함께 사용하세요.')
    frontend = Path(os.environ.get('FRONTEND_REPOSITORY_PATH', SERVICE_ROOT.parent / 'slime-frontend')).resolve()
    if args.apply:
        with hold_sprite_asset_update_lock():
            synchronize(frontend, True, rebuild=args.rebuild)
    else:
        synchronize(frontend)


if __name__ == '__main__':
    main()
