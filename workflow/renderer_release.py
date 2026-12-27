"""채택된 렌더러 쌍을 복원하거나 게임의 엔진 잠금과 비교한다."""
import argparse
import base64
import hashlib
import json
import re
import tarfile
from pathlib import Path
from tempfile import NamedTemporaryFile

import yaml

ENGINE_REPOSITORY = 'slime-engine'
ADAPTER_REPOSITORY = 'slime-frontend'
ENGINE = '@slime/engine'
PHASER = 'phaser'
PACKAGE = 'package.json'
LOCK = 'package-lock.json'
PACKED_METADATA = 'package/package.json'
SURFACE = 'field-surface'
FIELD = 'field'
ADAPTERS = 'packages'
MANIFEST = 'manifest.yaml'
VENDOR = 'vendor'
RELEASE_LOCK = 'renderer-release.lock.json'
MODULES = 'node_modules'
SCRIPTS = 'scripts'
BUILD_TOOLS = ('build-field-renderer.mjs', 'build-battle-renderer.mjs', 'renderer-output.mjs',
               'asset-list-module.mjs', 'prepare-map-assets.mjs')
ASSET_LOCKS = ('sprite-assets.lock.yaml', 'actor-ledger.lock.yaml', 'map-assets.lock.yaml')
FIELD_ENTRY = 'field-renderer.mjs'
FIELD_CONSTANT = 'FIELD_RENDERER_VERSION'
VERSION_PATTERN = r'[0-9]+\.[0-9]+\.[0-9]+'
ROOT = Path(__file__).resolve().parents[1]
VENDORS = {
    FIELD: ROOT / 'gui/ui/map/vendor/field-renderer',
    'battle': ROOT / 'gui/ui/battle/vendor/battle-renderer',
}
FILES = {
    FIELD: {'field-renderer.mjs', 'town-renderer.mjs', 'game-render-profile.mjs', 'phaser.mjs', 'LICENSE.phaser.md'},
    'battle': {'battle-renderer.mjs'},
}


def unified(version):
    return tuple(map(int, version.split('.'))) >= (1, 1, 0)


def validate_manifest(kind, manifest):
    if (not isinstance(manifest, dict) or manifest.get('package') != f'@slime/{kind}-renderer'
            or manifest.get('source_repository') != ENGINE_REPOSITORY
            or manifest.get('source_path') != f'src/{kind}'
            or manifest.get('adapter_repository') != ADAPTER_REPOSITORY
            or manifest.get('adapter_path') != f'packages/{kind}-renderer'
            or any(not re.fullmatch(VERSION_PATTERN, manifest.get(key, ''))
                   for key in ('version', 'engine_version'))
            or set(manifest.get('files', {})) != FILES[kind]):
        raise ValueError(f'{kind} 렌더러 배포 manifest 오류')
    if (unified(manifest['engine_version']) or unified(manifest['version'])) and manifest['version'] != manifest['engine_version']:
        raise ValueError(f'{kind} 엔진 불일치 · 렌더러와 공통 버전 필요')


SHEET_HEADER = 'const SLIME_RENDERER_SHEETS='
LEGACY_SHEET_DECLARATION = 'var sheets = '


def embedded_sheets(module: str) -> dict:
    """1.1.4부터 모듈 첫 줄의 JSON을 사용한다. 이전 채택본은 교체 전까지 읽는다."""
    if module.startswith(SHEET_HEADER):
        declaration = module[len(SHEET_HEADER):].split('\n', 1)[0]
        if not declaration.endswith(';'):
            raise ValueError('렌더러 좌표맵 선언 오류')
        sheets = json.loads(declaration[:-1])
    else:
        offset = module.index(LEGACY_SHEET_DECLARATION) + len(LEGACY_SHEET_DECLARATION)
        sheets, _ = json.JSONDecoder().raw_decode(module, offset)
    if not isinstance(sheets, dict) or not sheets:
        raise ValueError('렌더러 좌표맵 누락')
    return sheets


def read_bundle(kind, source, vendor):
    expected = yaml.safe_load((vendor / MANIFEST).read_bytes())
    manifest = yaml.safe_load((source / MANIFEST).read_bytes())
    if manifest != expected:
        raise ValueError('배포 manifest가 채택된 버전·해시와 일치하지 않습니다.')
    validate_manifest(kind, manifest)
    return verified_payload(manifest, source, vendor)


def verified_payload(manifest, source, vendor):
    """검증한 매니페스트가 지정한 파일만 읽는다. 이 단계에서는 설치하지 않는다."""
    payload = {}
    for name, digest in manifest['files'].items():
        data = (source / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError('배포 파일 해시 불일치: ' + name)
        payload[vendor / name] = data
    return payload


def pinned_runtime(frontend):
    """설치된 node_modules 대신 커밋 가능한 npm 잠금과 배포 패키지를 대조한다."""
    dependencies = json.loads((frontend / PACKAGE).read_bytes())['dependencies']
    packages = json.loads((frontend / LOCK).read_bytes())['packages']
    locked = packages[f'node_modules/{ENGINE}']
    version = locked['version']
    if not re.fullmatch(VERSION_PATTERN, version):
        raise ValueError('엔진 버전 형식 오류')
    archive = Path(VENDOR) / f'slime-engine-{version}.tgz'
    expected = f'file:{archive.as_posix()}'
    if any(value != expected for value in (
        dependencies[ENGINE], packages['']['dependencies'][ENGINE], locked['resolved']
    )):
        raise ValueError('엔진 패키지 경로와 npm 잠금 불일치')
    with (frontend / archive).open('rb') as stream:
        digest = base64.b64encode(hashlib.sha512(stream.read()).digest()).decode()
        if locked['integrity'] != f'sha512-{digest}':
            raise ValueError('엔진 패키지 SHA-512 불일치')
        stream.seek(0)
        with tarfile.open(fileobj=stream, mode='r:gz') as bundle:
            with bundle.extractfile(PACKED_METADATA) as metadata:
                engine = json.load(metadata)
    if engine['name'] != ENGINE or engine['version'] != version:
        raise ValueError('엔진 패키지 내부 버전 불일치')
    phaser = packages[f'node_modules/{PHASER}']['version']
    if any(value != phaser for value in (
        engine['peerDependencies'][PHASER], dependencies[PHASER], packages['']['dependencies'][PHASER],
        locked['peerDependencies'][PHASER],
    )):
        raise ValueError('게임과 엔진의 Phaser 버전 불일치')
    return version, phaser


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def release_inputs(frontend):
    """엔진 잠금과 어댑터·빌드 도구·에셋 입력을 경로에 독립적인 해시로 기록한다."""
    version, phaser = pinned_runtime(frontend)
    packages = frontend / ADAPTERS
    surface = json.loads((packages / SURFACE / PACKAGE).read_bytes())
    if surface['name'] != f'@slime/{SURFACE}' or not re.fullmatch(VERSION_PATTERN, surface['version']):
        raise ValueError('표면 어댑터 패키지 오류')
    sources = [frontend / SCRIPTS / name for name in BUILD_TOOLS]
    for name in [SURFACE, *(f'{kind}-renderer' for kind in VENDORS)]:
        sources.extend(path for path in (packages / name).rglob('*') if path.is_file()
                       and path.suffix in ('.ts', '.mjs', '.mts', '.json') and not path.name.endswith('.test.mjs'))
    digest = hashlib.sha256()
    for path in sorted(sources):
        digest.update(path.relative_to(frontend).as_posix().encode() + b'\0' + file_hash(path).encode())
    return dict(engine_version=version, phaser=phaser, surface_version=surface['version'],
                engine_sha256=file_hash(frontend / VENDOR / f'slime-engine-{version}.tgz'),
                adapters_sha256=digest.hexdigest(), assets={name: file_hash(frontend / name) for name in ASSET_LOCKS})


def verify_installed_engine(frontend, version):
    """빌드에서 실제로 import할 엔진이 고정한 압축 파일과 동일한지 검사한다."""
    installed = frontend / MODULES / ENGINE
    with tarfile.open(frontend / VENDOR / f'slime-engine-{version}.tgz', 'r:gz') as archive:
        for member in archive:
            if not member.isfile():
                continue
            relative = Path(member.name).relative_to('package')
            if '..' in relative.parts or (installed / relative).read_bytes() != archive.extractfile(member).read():
                raise ValueError(f'설치된 엔진과 잠금 불일치: {relative} · npm ci 필요')


def release_record(inputs, vendors):
    bundles = {}
    for kind, vendor in vendors.items():
        path = vendor / MANIFEST
        manifest = yaml.safe_load(path.read_bytes())
        bundles[kind] = dict(version=manifest['version'], manifest_sha256=file_hash(path))
    record = dict(inputs=inputs, bundles=bundles)
    if unified(inputs['engine_version']):
        record['version'] = inputs['engine_version']
    return record


def deploy_pair(staged, write):
    """두 빌드의 엔진 버전을 대조한 뒤 모듈을 먼저 설치하고 마지막에 매니페스트를 교체한다."""
    engines = set()
    for kind, (_, files) in staged.items():
        manifest = yaml.safe_load(files[MANIFEST])
        validate_manifest(kind, manifest)
        engines.add(manifest['engine_version'])
        for name, digest in manifest['files'].items():
            if hashlib.sha256(files[name]).hexdigest() != digest:
                raise ValueError(f'{kind} 배포 파일 해시 불일치 {name}')
    if set(staged) != set(FILES) or len(engines) != 1:
        raise ValueError('필드·전투 엔진 버전 불일치')
    for kind, (vendor, files) in staged.items():
        for name in sorted(FILES[kind]):
            write(vendor / name, files[name])
    for vendor, files in staged.values():
        write(vendor / MANIFEST, files[MANIFEST])


def check_versions(frontend):
    """빌드나 설치 없이 채택본과 게임의 버전 차이 및 배포 파일 손상을 한 번에 보고한다."""
    engine, phaser = pinned_runtime(frontend)
    packages = frontend / ADAPTERS
    surface = json.loads((packages / SURFACE / PACKAGE).read_bytes())
    if surface['name'] != f'@slime/{SURFACE}' or not re.fullmatch(VERSION_PATTERN, surface['version']):
        raise ValueError('표면 어댑터 패키지 오류')
    print(f'{ENGINE} {engine}, Phaser {phaser}, {surface["name"]} {surface["version"]}')
    issues = []
    if unified(engine) and surface['version'] != engine:
        issues.append('표면 엔진 불일치')
    for kind, vendor in VENDORS.items():
        manifest = yaml.safe_load((vendor / MANIFEST).read_bytes())
        try:
            validate_manifest(kind, manifest)
        except ValueError as error:
            issues.append(str(error))
            continue
        adapter = json.loads((packages / f'{kind}-renderer' / PACKAGE).read_bytes())
        print(f'{kind} 어댑터 {adapter["version"]}, 채택본 {manifest["version"]}, 엔진 {manifest["engine_version"]}')
        if adapter['name'] != manifest['package'] or adapter['version'] != manifest['version']:
            issues.append(f'{kind} 어댑터 불일치')
        if manifest['engine_version'] != engine:
            issues.append(f'{kind} 엔진 불일치')
        if kind == FIELD and (
            manifest.get('engine') != f'Phaser {phaser}' or adapter['peerDependencies'][PHASER] != phaser
        ):
            issues.append('필드 Phaser 불일치')
        try:
            verified_payload(manifest, vendor, vendor)
        except (OSError, ValueError) as error:
            issues.append(f'{kind} {error}')
    lock = packages / RELEASE_LOCK
    if unified(engine) and not lock.exists():
        issues.append('렌더러 배포 잠금 누락')
    if lock.exists() and json.loads(lock.read_bytes()) != release_record(release_inputs(frontend), VENDORS):
        issues.append('렌더러 배포 잠금 불일치')
    if issues:
        raise ValueError(', '.join(issues))
    print('렌더러 버전과 배포 파일 해시 일치')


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
        manifest = yaml.safe_load((vendor / MANIFEST).read_bytes())
        validate_manifest(kind, manifest)
        versions.add(manifest['engine_version'])
        source = root / f'{kind}-renderer' / manifest['version']
        staged.update(read_bundle(kind, source, vendor))
    if len(versions) != 1:
        raise ValueError('필드·전투 엔진 버전 불일치')
    lock = root / RELEASE_LOCK
    if lock.exists():
        record = json.loads(lock.read_bytes())
        inputs = record['inputs']
        if unified(inputs['engine_version']) and inputs['surface_version'] != inputs['engine_version']:
            raise ValueError('보관본 표면 버전 불일치')
        if inputs['engine_version'] not in versions or record != release_record(inputs, VENDORS):
            raise ValueError('보관본과 채택 매니페스트 불일치')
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
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--source', type=Path)
    mode.add_argument('--check-versions', type=Path, metavar='FRONTEND', help='게임과 설치된 렌더러만 읽어 비교')
    args = parser.parse_args()
    if args.check_versions is None:
        install_release(args.source)
    else:
        try:
            check_versions(args.check_versions)
        except (OSError, ValueError, KeyError, TypeError, tarfile.TarError, yaml.YAMLError) as error:
            parser.exit(1, f'렌더러 통합 점검 실패: {error}\n')
