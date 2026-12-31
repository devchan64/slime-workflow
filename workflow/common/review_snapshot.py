"""독립 리뷰 자식 프로세스가 한 발행 세대의 파일만 읽도록 입력을 격리한다."""
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
import fcntl
from hashlib import sha256
import os
from pathlib import Path
import shutil
import stat
import subprocess
from tempfile import NamedTemporaryFile, TemporaryDirectory
from typing import NamedTuple

from workflow.common.asset_contract import ASSET_REPOSITORY_NAME, ASSET_ROOT_VARIABLE
from workflow.common.map_asset_sources import TERRAIN_COST_DOCUMENT, SERVER_REFERENCE_VARIABLE
from workflow.common.map_consumer_lock import MAP_LOCK_ENV, resolve_map_consumer_lock
from workflow.common.review_publication import (
    CONSUMER_LOCKS, EXPECTED_PUBLICATION, PublicationChanged, asset_root, publication_digest,
    publication_paths, verify_publication,
)
from workflow.common.review_service import ROOT

SNAPSHOT_DIRECTORY = ROOT / '.tmp/review-inputs'
CACHE_DIRECTORY = 'objects'
CACHE_LOCK = 'capture.lock'
READ_ONLY = 0o444
DIGEST_LENGTH = sha256().digest_size * 2
IGNORED_DIRECTORY = '__pycache__'
BYTECODE_SUFFIX = '.pyc'
GIT_CLONE = ('git', 'clone', '--quiet', '--shared', '--no-checkout', '--')
GIT_INDEX = ('git', 'read-tree', 'HEAD')
GIT_FILES = ('git', 'ls-files', '-z')
ASSET_INPUTS = ('assets', 'ledger', 'asset_service', 'config', 'vendor', 'LICENSE')
RETIRED_BATTLEFIELD_FIXTURE = Path('src/dev/battlefield-fixtures.json')
FRONTEND_INPUTS = ('src', 'scripts', 'packages', 'public')
DEPENDENCIES = 'node_modules'
SERVER_DIRECTORY = 'slime-server'
CACHE_THRESHOLD = 128 * 1024
SOURCE_FRONTEND = ContextVar('review_source_frontend', default=None)
SOURCE_GENERATION = ContextVar('review_source_generation', default=None)


def source_frontend(frontend):
    return SOURCE_FRONTEND.get() or frontend


class FileIdentity(NamedTuple):
    device: int
    inode: int
    changed_ns: int
    modified_ns: int
    size: int
    mode: int


def file_identity(path):
    info = path.lstat()
    return FileIdentity(info.st_dev, info.st_ino, info.st_ctime_ns, info.st_mtime_ns, info.st_size, info.st_mode)


def inventory(root, entries):
    """복사 중 교체·추가·삭제된 원본을 탐지한다. 라이선스 링크는 저장소 내부만 허용한다."""
    result = {}
    for entry in entries:
        path = root / entry
        if path.is_symlink():
            raise ValueError(f'검수 입력 루트 링크 거절: {path}')
        if not path.exists():
            continue
        for item in path.rglob('*') if path.is_dir() else [path]:
            if IGNORED_DIRECTORY in item.parts or item.suffix == BYTECODE_SUFFIX:
                continue
            identity = file_identity(item)
            if stat.S_ISDIR(identity.mode):
                continue
            if stat.S_ISLNK(identity.mode):
                if Path(os.readlink(item)).is_absolute() or not item.resolve(strict=True).is_relative_to(root):
                    raise ValueError(f'검수 입력 외부 링크 거절: {item}')
            elif not stat.S_ISREG(identity.mode):
                raise ValueError(f'일반 파일이 아닌 검수 입력: {item}')
            result[item.relative_to(root)] = identity
    return result


def copy_asset_inputs(source, target, cache):
    """큰 파일은 독립 복제한 읽기 전용 캐시끼리만 공유한다. 원본 inode는 연결하지 않는다."""
    before = inventory(source, ASSET_INPUTS)
    used = set()
    for relative, identity in before.items():
        original = source / relative
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        if stat.S_ISLNK(identity.mode):
            destination.symlink_to(os.readlink(original))
        elif identity.size < CACHE_THRESHOLD:
            shutil.copyfile(original, destination)
            destination.chmod(READ_ONLY)
        else:
            key = sha256(os.fsencode(original) + repr(identity).encode()).hexdigest()
            cached = cache / key
            if not cached.exists():
                with NamedTemporaryFile(dir=cache) as temporary:
                    shutil.copyfile(original, temporary.name)
                    os.chmod(temporary.name, READ_ONLY)
                    try:
                        os.link(temporary.name, cached)
                    except FileExistsError:
                        pass
            destination.hardlink_to(cached)
            used.add(cached)
    if before != inventory(source, ASSET_INPUTS):
        raise PublicationChanged('복제 중 에셋 또는 원장 교체')
    # 이전 실행이 사용하는 사본은 링크가 남아 있으므로 캐시에서 분리해도 유지된다.
    for path in cache.iterdir():
        if len(path.name) == DIGEST_LENGTH and path not in used:
            path.unlink(missing_ok=True)


def copy_frontend(source, target):
    """Git 출처를 유지하되 생성 모듈과 npm 출력은 별도 작업 디렉터리에만 쓴다."""
    subprocess.run([*GIT_CLONE, str(source), str(target)], check=True)
    subprocess.run(GIT_INDEX, cwd=target, check=True)
    tracked = subprocess.check_output(GIT_FILES, cwd=source)
    files = {Path(os.fsdecode(name)) for name in tracked.split(b'\0') if name}
    files.update(inventory(source, FRONTEND_INPUTS))
    files.discard(RETIRED_BATTLEFIELD_FIXTURE)
    for relative in files:
        original = source / relative
        if not original.is_file():
            continue
        if not original.resolve().is_relative_to(source):
            raise ValueError(f'프론트엔드 외부 링크 거절: {relative}')
        destination = target / relative
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(original, destination)
        if relative.as_posix() in CONSUMER_LOCKS:
            destination.chmod(READ_ONLY)
    (target / DEPENDENCIES).symlink_to(source / DEPENDENCIES, target_is_directory=True)


@contextmanager
def snapshot_environment(frontend, frozen, assets, lock, generation):
    """빌드 전용 자식 내부에서만 판독 경로를 바꾸고, 기록에는 원래 저장소를 남긴다."""
    source_paths = publication_paths(frontend)
    settings = {ASSET_ROOT_VARIABLE: str(assets), MAP_LOCK_ENV: str(lock),
                SERVER_REFERENCE_VARIABLE: str(lock.parent), EXPECTED_PUBLICATION: generation}
    previous = {name: os.environ.get(name) for name in settings}
    source_token = SOURCE_FRONTEND.set(frontend)
    generation_token = SOURCE_GENERATION.set(generation)
    try:
        os.environ.update(settings)
        frozen_paths = publication_paths(frozen)
        hashes = {str(p): sha256(p.read_bytes()).digest() for p in frozen_paths if p.is_file()}
        # 감시 해시에는 절대 경로도 포함된다. 사본의 바이트를 원래 경로에 대응시켜 검증한다.
        captured = {str(path): hashes[str(copy)] for path, copy in zip(source_paths, frozen_paths, strict=True)
                    if str(copy) in hashes}
        if publication_digest(source_paths, captured) != generation:
            raise PublicationChanged('복제한 원장 또는 소비자 입력이 감시 세대와 다름')
        os.environ[EXPECTED_PUBLICATION] = publication_digest(frozen_paths, hashes)
        yield
    finally:
        SOURCE_FRONTEND.reset(source_token)
        SOURCE_GENERATION.reset(generation_token)
        for name, value in previous.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def verify_review_maps(root: Path, lock: Path, generation: str | None = None) -> None:
    """감시 세대의 파일 목록·해시 차이만 재시도한다. 조회 실패와 직접 빌드 오류는 그대로 보고한다."""
    from workflow.domains.map_assets.source_consistency import inspect_hermes_map_sources
    from workflow.domains.map_assets.source_contract import MAP_SOURCES_MATCHED, MAP_SOURCES_MISMATCHED

    try:
        result = inspect_hermes_map_sources(root, lock)
    except subprocess.CalledProcessError as error:
        raise ValueError(f'맵 등록부 조회 실패 (종료 코드 {error.returncode}). 원장 발행 상태를 확인하세요.') from error
    if result['status'] != MAP_SOURCES_MATCHED:
        paths = result.get('mismatched_paths', [])
        detail = ', '.join(paths) if paths else result.get('note', '상세 경로 없음')
        if generation and result['status'] == MAP_SOURCES_MISMATCHED:
            raise PublicationChanged(f'맵 원본·등록부·소비자 잠금 동기화 대기 ({generation}): {detail}')
        raise ValueError(f'맵 원본·등록부·소비자 잠금 사전 검사 실패 ({lock}): {detail}')


@contextmanager
def review_snapshot(frontend):
    """캡처 경계에서만 실시간 발행 상태를 확인한다. 이후 발행은 다음 감시 회차가 맡는다."""
    generation = os.environ.get(EXPECTED_PUBLICATION)
    if not generation:
        yield frontend
        return
    verify_publication(frontend)
    cache = SNAPSHOT_DIRECTORY / CACHE_DIRECTORY
    cache.mkdir(parents=True, exist_ok=True, mode=0o700)
    cache.chmod(0o700)
    with TemporaryDirectory(dir=SNAPSHOT_DIRECTORY, prefix=generation[:12] + '-') as directory:
        root = Path(directory)
        assets = root / ASSET_REPOSITORY_NAME
        frozen = root / frontend.name
        source_lock = resolve_map_consumer_lock(asset_root(frontend))
        lock = root / SERVER_DIRECTORY / source_lock.name
        lock.parent.mkdir()
        try:
            copy_frontend(frontend, frozen)
            # 캐시 정리와 다른 검수 실행의 복제만 직렬화한다. 발행 잠금은 점유하지 않는다.
            with (SNAPSHOT_DIRECTORY / CACHE_LOCK).open('a') as guard:
                fcntl.flock(guard, fcntl.LOCK_EX)
                copy_asset_inputs(asset_root(frontend), assets, cache)
            policy_root = source_lock.parent
            if not source_lock.exists() and os.environ.get(SERVER_REFERENCE_VARIABLE):
                policy_root = Path(os.environ[SERVER_REFERENCE_VARIABLE])
            for source, target in ((source_lock, lock),
                                   (policy_root / TERRAIN_COST_DOCUMENT, lock.parent / TERRAIN_COST_DOCUMENT)):
                if source.is_file():
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
                    target.chmod(READ_ONLY)
        except FileNotFoundError:
            verify_publication(frontend)
            raise
        verify_publication(frontend)
        with snapshot_environment(frontend, frozen, assets, lock, generation):
            # UI 전용 빌드도 동일한 사본 검사를 통과해야 스냅샷으로 확정한다.
            verify_review_maps(assets, lock, generation)
            print(f'{datetime.now().astimezone().isoformat()}/review/snapshot {generation}', flush=True)
            yield frozen
