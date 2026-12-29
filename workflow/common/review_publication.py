"""리뷰가 에셋 발행 중간 상태를 읽거나 이전 세대 결과를 게시하지 않도록 한다."""
from contextlib import ExitStack, contextmanager
import fcntl
from hashlib import sha256
import os
import subprocess
from pathlib import Path

from workflow.common.asset_contract import (
    ASSET_ROOT_VARIABLE, ASSET_REPOSITORY_NAME, MAP_LOCK_FILENAME, SPRITE_LOCK_FILENAME,
)
from workflow.common.asset_registrations import DELIVERY_DIRECTORY, DELIVERY_LOCK, MANIFEST_PATH
from workflow.common.map_consumer_lock import resolve_map_consumer_lock

EXPECTED_PUBLICATION = 'SLIME_REVIEW_EXPECTED_PUBLICATION'
CONSUMER_LOCKS = (MAP_LOCK_FILENAME, SPRITE_LOCK_FILENAME, 'actor-ledger.lock.yaml', 'ui-assets.lock.yaml')
LABELS = 'assets/ui/animation-labels.yaml'
# asset_service.local_asset_paths의 등록 순서와 ledger_publisher의 출력 잠금.
WRITER_LOCKS = ('sprite-asset-update.lock', DELIVERY_LOCK, 'sync.lock', 'table-export.lock')


class PublicationChanged(Exception):
    """발행이 끝난 뒤 새 스냅샷으로 전체 빌드를 다시 시작해야 한다."""


def asset_root(frontend: Path) -> Path:
    return Path(os.environ.get(ASSET_ROOT_VARIABLE) or frontend.parent / ASSET_REPOSITORY_NAME).resolve()


def publication_paths(frontend: Path) -> tuple[Path, ...]:
    assets = asset_root(frontend)
    return (assets / MANIFEST_PATH, resolve_map_consumer_lock(assets), assets / LABELS,
            *(frontend / name for name in CONSUMER_LOCKS))


@contextmanager
def publication_guard(frontend: Path):
    """기존 잠금만 비차단 공유 방식으로 잡는다. 렌더링 중에는 발행자를 막지 않는다."""
    directory = asset_root(frontend) / DELIVERY_DIRECTORY
    with ExitStack() as stack:
        for name in WRITER_LOCKS:
            try:
                stream = stack.enter_context((directory / name).open('rb'))
            except FileNotFoundError:
                continue
            try:
                fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError as error:
                raise PublicationChanged(f'원장 발행 중 {name}') from error
        yield


def publication_digest(paths, hashes):
    """경로 순서와 누락 여부까지 비교한다. 감시기의 SHA-256 캐시를 재사용한다."""
    digest = sha256()
    for path in paths:
        digest.update(os.fsencode(path) + b'\0')
        digest.update(hashes.get(str(path), b'').hex().encode() + b'\0')
    return digest.hexdigest()


def verify_publication(frontend: Path):
    """잠금을 다음 단계까지 유지하지 않고 현재 세대만 확인한다."""
    with checked_publication(frontend):
        return


@contextmanager
def checked_publication(frontend: Path):
    """감시 실행에서만 준비 전과 최종 교체 직전에 같은 발행 입력인지 확인한다."""
    expected = os.environ.get(EXPECTED_PUBLICATION)
    if not expected:
        yield
        return
    paths = publication_paths(frontend)
    with publication_guard(frontend):
        hashes = {}
        for path in paths:
            try:
                hashes[str(path)] = sha256(path.read_bytes()).digest()
            except FileNotFoundError:
                continue
        if publication_digest(paths, hashes) != expected:
            raise PublicationChanged('감시 이후 원장 또는 소비자 입력 변경')
        yield


@contextmanager
def publication_read(frontend: Path):
    """긴 판독 동안 발행자를 막지 않고, 실패한 판독도 같은 입력에서 실행됐는지 확인한다."""
    verify_publication(frontend)
    try:
        yield
    except (ValueError, FileNotFoundError, subprocess.CalledProcessError) as failure:
        try:
            verify_publication(frontend)
        except PublicationChanged as changed:
            raise changed from failure
        raise
    verify_publication(frontend)
