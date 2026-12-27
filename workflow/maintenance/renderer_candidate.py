"""공통 버전 후보는 임시 작업본에서만 빌드한다. 검증이 끝난 후보만 채택한다."""
import json
import os
import re
import shutil
import subprocess
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from workflow.renderer_release import (
    ADAPTERS, ENGINE, FIELD_ENTRY, LOCK, MODULES, PACKAGE, SCRIPTS, SURFACE, VENDOR,
    VERSION_PATTERN, file_hash, verify_installed_engine,
)

ENGINE_REPO = 'slime-engine'
FRONTEND_REPO = 'slime-frontend'
ASSETS_REPO = 'slime-assets'
ENGINE_PATH = 'ENGINE_REPOSITORY_PATH'
SOURCE = 'src'
DISTRIBUTION = 'dist'
RELEASES = 'releases'
METADATA = 'manifest.json'
RUNTIME_VERSION = Path(SOURCE) / 'version.mjs'
ENGINE_FILES = (PACKAGE, LOCK, SOURCE, SCRIPTS, 'contracts', 'tests', 'tsconfig.json', 'README.md', 'LICENSE')
GAME_FILES = (PACKAGE, LOCK, ADAPTERS, SOURCE, SCRIPTS, VENDOR, 'tsconfig.json', 'tsconfig.app.json')
FIELD_PACKAGE = Path(ADAPTERS) / 'field-renderer'
FIELD_GUIDE = FIELD_PACKAGE / 'README.md'
FIELD_EXPORT = "export * from '@slime/engine/field';\n"
ADAPTER_FILES = tuple(Path(ADAPTERS) / name / PACKAGE for name in ('field-renderer', 'battle-renderer', SURFACE))
GAME_OUTPUTS = (Path(PACKAGE), Path(LOCK), FIELD_GUIDE, FIELD_PACKAGE / FIELD_ENTRY, *ADAPTER_FILES)
ENGINE_OUTPUTS = (Path(PACKAGE), Path(LOCK), RUNTIME_VERSION)
INSTALLED = Path(MODULES) / ENGINE
NPM_METADATA = Path(MODULES) / '.package-lock.json'
FIRST_VERSION = (1, 1, 0)
GUIDE_HISTORY = '회귀 확인'
LEGACY_EXPORT = "export const FIELD_RENDERER_VERSION = '{}';\n"
NPM_CACHE = 'npm_config_cache'
CACHE_DIRECTORY = '.npm-cache'
NPM = 'npm'


def version_tuple(value):
    if not re.fullmatch(VERSION_PATTERN, value):
        raise ValueError(f'엔진 버전 형식 오류 {value}')
    return tuple(map(int, value.split('.')))


def next_version(requested, adopted):
    """엔진에서 미리 올린 버전은 한 번만 사용하고, 동일 버전의 입력 변경은 패치를 올린다."""
    target = version_tuple(requested)
    current = version_tuple(adopted)
    if target[:2] != FIRST_VERSION[:2] or target < current:
        raise ValueError(f'1.1.x 엔진 버전 확인 필요 {requested} / {adopted}')
    if target > current:
        return requested
    return f'{target[0]}.{target[1]}.{target[2] + 1}'


def package_version(root):
    return json.loads((root / PACKAGE).read_bytes())['version']


def engine_root(frontend):
    return Path(os.environ.get(ENGINE_PATH, frontend.parent / ENGINE_REPO)).resolve()


def fingerprint(root, names):
    paths = []
    for name in names:
        path = root / name
        paths.extend(path.rglob('*') if path.is_dir() else [path])
    return {path.relative_to(root): file_hash(path) for path in paths if path.is_file()}


def engine_changed(engine, frontend, version):
    if package_version(engine) != version:
        return True
    shipped = (PACKAGE, SOURCE, Path(SCRIPTS) / 'renderers.mjs', 'LICENSE', 'README.md')
    return fingerprint(engine, shipped) != fingerprint(frontend / INSTALLED, shipped)


def copy_inputs(source, destination, names):
    destination.mkdir()
    for name in names:
        path = source / name
        if path.is_dir():
            shutil.copytree(path, destination / name, symlinks=True)
        else:
            shutil.copy2(path, destination / name)


def update_adapters(game, version):
    """현재 패키지 값과 안내 첫 단락만 갱신한다. 과거 변경 기록은 유지한다."""
    guide = game / FIELD_GUIDE
    intro, separator, history = guide.read_text().partition(GUIDE_HISTORY)
    entry = game / FIELD_PACKAGE / FIELD_ENTRY
    old_field = package_version(game / FIELD_PACKAGE)
    if entry.read_text() == FIELD_EXPORT + LEGACY_EXPORT.format(old_field):
        entry.write_text(FIELD_EXPORT)
    previous_versions = set()
    for relative in ADAPTER_FILES:
        path = game / relative
        package = json.loads(path.read_bytes())
        old = package['version']
        if version_tuple(old) >= version_tuple(version):
            raise ValueError(f'어댑터 버전 역행 {relative} {old} → {version}')
        package['version'] = version
        path.write_text(json.dumps(package, indent=2, ensure_ascii=False) + '\n')
        if relative.parent == FIELD_PACKAGE or relative.parent.name == SURFACE:
            previous_versions.add(old)
    for old in previous_versions:
        intro = re.sub(r'(?<![.0-9])' + re.escape(old) + r'(?![0-9])', version, intro)
    guide.write_text(intro + separator + history)


def build_candidate(engine, game, version):
    env = {**os.environ, NPM_CACHE: str(engine.parent / CACHE_DIRECTORY)}
    if package_version(engine) != version:
        subprocess.run([NPM, 'version', version, '--no-git-tag-version', '--ignore-scripts'], cwd=engine, env=env, check=True)
    subprocess.run([NPM, 'run', 'release'], cwd=engine, env=env, check=True)
    release = engine / RELEASES / version
    metadata = json.loads((release / METADATA).read_bytes())
    archive = Path(VENDOR) / f'slime-engine-{version}.tgz'
    if metadata['version'] != version or metadata['name'] != ENGINE or archive.name not in metadata['files']:
        raise ValueError('엔진 릴리스 정보 오류')
    for name, digest in metadata['files'].items():
        if file_hash(release / name) != digest:
            raise ValueError(f'엔진 릴리스 파일 손상 {name}')
    target = game / archive
    if target.exists() and file_hash(target) != file_hash(release / archive.name):
        raise ValueError('이미 사용한 엔진 압축 파일 버전입니다.')
    shutil.copy2(release / archive.name, target)
    update_adapters(game, version)
    # 오프라인 설치에서 레지스트리 조회를 생략한다. 실제 peer 호환성은 npm ls와 엔진 빌더가 검사한다.
    subprocess.run([NPM, 'install', '--offline', '--ignore-scripts', '--no-audit', '--no-fund',
                    '--legacy-peer-deps', '--save-exact', f'file:{archive.as_posix()}'], cwd=game, env=env, check=True)
    subprocess.run([NPM, 'ls', ENGINE, 'phaser'], cwd=game, env=env, check=True)
    verify_installed_engine(game, version)
    return archive


@contextmanager
def replace_directory(source, target):
    """별도 파일 시스템에서도 디렉터리 전환이 가능하도록 대상과 같은 부모에 임시 복사한다."""
    with TemporaryDirectory(dir=target.parent) as temp:
        previous = Path(temp) / 'previous'
        pending = Path(temp) / 'pending'
        shutil.copytree(source, pending)
        if target.exists():
            target.rename(previous)
        try:
            pending.rename(target)
            yield
        except BaseException:
            if target.exists():
                target.rename(Path(temp) / 'failed')
            if previous.exists():
                previous.rename(target)
            raise


@dataclass
class Candidate:
    engine: Path
    game: Path
    archive: Path
    version: str

    @contextmanager
    def adopt(self, frontend, write):
        """호출자가 설치 후 검사를 마칠 때까지 이전 모듈과 빌드 결과를 보관한다."""
        engine = engine_root(frontend)
        release = engine / RELEASES / self.version
        source = self.engine / RELEASES / self.version
        if release.exists() and fingerprint(release, ['.']) != fingerprint(source, ['.']):
            raise ValueError(f'같은 버전의 다른 엔진 릴리스가 있습니다. {self.version}')
        for relative in ENGINE_OUTPUTS:
            write(engine / relative, (self.engine / relative).read_bytes())
        for relative in (*GAME_OUTPUTS, self.archive, NPM_METADATA):
            write(frontend / relative, (self.game / relative).read_bytes())
        with replace_directory(self.game / INSTALLED, frontend / INSTALLED), \
             replace_directory(self.engine / DISTRIBUTION, engine / DISTRIBUTION):
            verify_installed_engine(frontend, self.version)
            yield
            if not release.exists():
                release.parent.mkdir(exist_ok=True)
                with TemporaryDirectory(dir=release.parent) as temp:
                    pending = Path(temp) / self.version
                    shutil.copytree(source, pending)
                    pending.rename(release)


def prepare_candidate(frontend, root, version):
    engine = engine_root(frontend)
    local_engine = root / ENGINE_REPO
    game = root / FRONTEND_REPO
    copy_inputs(engine, local_engine, ENGINE_FILES)
    copy_inputs(frontend, game, (*GAME_FILES, MODULES, *(path.name for path in frontend.glob('*lock.yaml'))))
    (root / ASSETS_REPO).symlink_to((frontend.parent / ASSETS_REPO).resolve(), target_is_directory=True)
    (local_engine / MODULES).symlink_to(engine / MODULES, target_is_directory=True)
    archive = build_candidate(local_engine, game, version)
    return Candidate(local_engine, game, archive, version)


def source_snapshot(engine, frontend):
    """빌드 중 다른 편집자가 바꾼 입력과 채택 대상 파일을 덮어쓰지 않는다."""
    return (fingerprint(engine, ENGINE_FILES),
            fingerprint(frontend, (*GAME_FILES, NPM_METADATA, INSTALLED)))
