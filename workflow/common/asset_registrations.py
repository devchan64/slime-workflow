"""에셋 원장의 등록 행을 조회하고 편집한 행만 에셋 서비스 트랜잭션에 전달한다."""
from workflow.common.asset_contract import ASSET_REPOSITORY_NAME
from workflow.common.content_storage import CONTENT_ORIGIN_VARIABLE, uses_content_database
from functools import lru_cache
from pathlib import Path
import json
from hashlib import sha256
import os
import fcntl
from contextlib import contextmanager
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
import subprocess
import sys
from threading import local, Lock
import yaml

from workflow.common.map_sprite_size import validate_changed_map_sprites
from workflow.common.strict_yaml import load_unique_mapping


class RegistrationLoader(yaml.CSafeLoader):
    pass


RegistrationLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, load_unique_mapping)

REGISTRATION_BEFORE = 'before'
REGISTRATION_AFTER = 'after'
REGISTRATION_CONFLICT = 'conflict'
MANIFEST_PATH = 'ledger/manifest.yaml'
DELIVERY_DIRECTORY = '.local/content-ledger'
DELIVERY_LOCK = 'registration.lock'
PENDING_FILENAME = 'registration-pending.json'
REGISTRATION_ENDPOINT = '/internal/v1/content/registrations'
ASSET_PYTHON = '.local/venvs/asset-service/bin/python'
REGISTRATION_STORE_MODULE = 'asset_service.registration_store'
REGISTRATION_READER_MODULE = 'asset_service.registrations'
MANIFEST_HASH_OPTION = '--with-manifest-hash'
SERVICE_ROOT = Path(__file__).resolve().parents[3] / ASSET_REPOSITORY_NAME


@lru_cache(maxsize=3)
def catalog_snapshot(root, generation):
    result = subprocess.run([sys.executable, '-m', REGISTRATION_READER_MODULE, str(root), MANIFEST_HASH_OPTION],
                            cwd=SERVICE_ROOT, check=True, capture_output=True)
    response = json.loads(result.stdout)
    if response.get('manifestHash') != sha256(generation).hexdigest() or (root/MANIFEST_PATH).read_bytes() != generation:
        raise ValueError('카탈로그 조회 중 등록 원장 세대 변경')
    # 읽기 전용 조회는 원장 복원기가 검증한 JSON을 그대로 사용한다.
    return json.dumps(response['catalog'], ensure_ascii=False, allow_nan=False).encode(), frozenset(response['immutableImages'])


@lru_cache(maxsize=3)
def _editable_yaml(catalog_json):
    return yaml.dump(json.loads(catalog_json), Dumper=yaml.CSafeDumper, allow_unicode=True, sort_keys=False).encode()


# lru_cache는 동시에 빗나간 요청의 중복 실행을 막지 않는다.
_catalog_lock = Lock()


def registration_catalog(root, *, editable=False):
    root = Path(root).resolve()
    manifest = root / MANIFEST_PATH
    generation = manifest.read_bytes()
    with _catalog_lock:
        catalog_json, immutable_images = catalog_snapshot(root, generation)
        raw = _editable_yaml(catalog_json) if editable else catalog_json
    if generation != manifest.read_bytes():
        raise ValueError('등록 원장 캐시 조회 중 세대 변경')
    return raw, immutable_images


def registration_snapshot(root):
    """편집과 복구에 사용되는 기존 YAML 바이트 형식을 유지한다."""
    return registration_catalog(root, editable=True)


def registration_bytes(root):
    return registration_snapshot(root)[0]


def registration_changes(before, after):
    def by_path(raw):
        items = yaml.load(raw, Loader=RegistrationLoader)['assets']
        indexed = {item['path']:item for item in items}
        if len(items) != len(indexed):
            raise ValueError('에셋 경로 중복')
        return indexed
    old, new = by_path(before), by_path(after)
    changed = sorted(path for path in old.keys() | new.keys() if old.get(path) != new.get(path))
    # 기존 초과본을 한 건씩 교체할 수 있도록 이번에 등록할 활성 행만 검사한다.
    validate_changed_map_sprites(changed, new)
    return {REGISTRATION_BEFORE:[old[p] for p in changed if p in old], REGISTRATION_AFTER:[new[p] for p in changed if p in new]}


class RegistrationEdit:
    """파일 편집 묶음에서 등록 변경을 식별하는 메모리 객체. 디스크 경로로 변환할 수 없다."""
    @classmethod
    def open(cls, root):
        return cls(root)

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.original = None

    def __hash__(self):
        return hash(self.root)

    def __eq__(self, other):
        return isinstance(other, RegistrationEdit) and other.root == self.root

    name = 'asset_registrations'

    def __str__(self):
        return 'content.asset_registrations'

    def __lt__(self, other):
        return str(self) < str(other)

    def __gt__(self, other):
        return str(self) > str(other)

    def resolve(self):
        return self.root / MANIFEST_PATH

    def is_symlink(self):
        return self.resolve().is_symlink()

    def exists(self):
        return self.resolve().is_file()

    def is_file(self):
        return self.exists()

    def read_image_catalog(self):
        raw, immutable_images = registration_snapshot(self.root)
        if self.original is None:
            self.original = raw
        return yaml.load(raw, Loader=RegistrationLoader), immutable_images

    def read_bytes(self):
        raw = registration_bytes(self.root)
        if self.original is None:
            self.original = raw
        return raw

    def read_text(self, encoding='utf-8'):
        return self.read_bytes().decode(encoding)

    def write_text(self, text, encoding='utf-8'):
        self.write_bytes(text.encode(encoding))

    def write_bytes(self, raw):
        if self.original is None:
            raise ValueError('등록 정보 편집 기준이 없습니다.')
        changes = registration_changes(self.original, raw)
        if changes[REGISTRATION_BEFORE] or changes[REGISTRATION_AFTER]:
            with registration_edit(self.root) as marker:
                request = dict(changes, manifest=sha256(self.resolve().read_bytes()).hexdigest())
                try:
                    save_pending(marker, request)
                except OSError as error:
                    if marker.exists():
                        raise RegistrationPending('등록 전달 기록의 저장 확인이 필요합니다.') from error
                    raise
                finish_registration(self.root, marker, initial=True)
        self.original = raw


class RegistrationPending(RuntimeError):
    """커밋 가능성이 있어 원본과 잠금을 단독으로 복원하면 안 된다."""


_held = local()


@contextmanager
def registration_edit(root=None):
    """파일을 읽고 변경하는 동안 같은 저장소의 복구와 편집을 직렬화한다."""
    root = Path(root if root is not None else os.environ.get('SLIME_ASSETS_ROOT', SERVICE_ROOT)).resolve(strict=True)
    with registration_lock(root) as marker:
        if marker.exists():
            finish_registration(root, marker)
        yield marker


@contextmanager
def registration_lock(root):
    # 동기화 → 발행 → 등록처럼 같은 스레드에서 중첩될 때만 기존 flock을 사용한다.
    key = (os.getpid(), root)
    active = _held.__dict__.setdefault('locks', {})
    if key in active:
        yield active[key]
        return
    state = root/DELIVERY_DIRECTORY
    if state.resolve() != state:
        raise ValueError('등록 전달 경로 오류')
    state.mkdir(parents=True, exist_ok=True)
    with (state/DELIVERY_LOCK).open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        marker = state/PENDING_FILENAME
        if marker.is_symlink():
            raise ValueError('등록 전달 링크 거절')
        active[key] = marker
        try:
            yield marker
        finally:
            del active[key]


def sync_directory(directory):
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save_pending(marker, request):
    # 파일과 소비자 잠금을 쓴 뒤, DB 요청을 보내기 전에 변경 행만 보존한다.
    with NamedTemporaryFile(dir=marker.parent, delete=False) as temp:
        temp.write(json.dumps(request, allow_nan=False).encode())
        temp.flush()
        os.fsync(temp.fileno())
    os.replace(temp.name, marker)
    sync_directory(marker.parent)


class RegistrationConflict(RegistrationPending):
    """대기 요청과 원장이 충돌하면 파일과 복구 기록을 보존한다."""


def registration_state(root, request):
    """경로가 바뀐 동일 ID도 검사한다. 전후가 같으면 반영 완료로 보고 재전송하지 않는다."""
    rows = yaml.load(registration_bytes(root), Loader=RegistrationLoader)['assets']
    targets = request[REGISTRATION_BEFORE] + request[REGISTRATION_AFTER]
    paths = {row['path'] for row in targets}
    identities = {(row['managementId'], row['version']) for row in targets}
    actual = {row['path']: row for row in rows if row['path'] in paths
              or (row['managementId'], row['version']) in identities}
    for state in (REGISTRATION_AFTER, REGISTRATION_BEFORE):
        if actual == {row['path']: row for row in request[state]}:
            return state
    return REGISTRATION_CONFLICT


def published(root, request):
    return registration_state(root, request) == REGISTRATION_AFTER


def prepare_retry(root, marker, request):
    manifest = root/MANIFEST_PATH
    generation = manifest.read_bytes()
    state = registration_state(root, request)
    if generation != manifest.read_bytes():
        raise RegistrationPending('복구 확인 중 원장 세대가 변경되었습니다. 다음 동기화에서 재확인합니다.')
    if state == REGISTRATION_CONFLICT:
        paths = sorted({row['path'] for row in request[REGISTRATION_BEFORE] + request[REGISTRATION_AFTER]})
        raise RegistrationConflict('등록 충돌 또는 부분 반영으로 복구 중단: ' + ', '.join(paths))
    manifest_hash = sha256(generation).hexdigest()
    if state == REGISTRATION_BEFORE and request['manifest'] != manifest_hash:
        request['manifest'] = manifest_hash
        save_pending(marker, request)
    return state


def submit_registration(root, request):
    if os.environ.get(CONTENT_ORIGIN_VARIABLE) and uses_content_database():
        from workflow.domains.map_assets.database_client import execute_content_api_request
        execute_content_api_request('POST', REGISTRATION_ENDPOINT, request)
    else:
        if root != SERVICE_ROOT:
            raise ValueError('등록 정보 저장소 오류')
        interpreter = SERVICE_ROOT / ASSET_PYTHON
        subprocess.run([str(interpreter), '-m', REGISTRATION_STORE_MODULE],
                       cwd=SERVICE_ROOT, check=True, input=json.dumps(request).encode())


def finish_registration(root, marker, *, initial=False):
    """최초 제출 전 충돌은 요청을 철회한다. 복구 중 충돌이나 결과 불명은 기록을 보존한다."""
    try:
        request = json.loads(marker.read_bytes())
        if initial:
            state = registration_state(root, request)
            if state == REGISTRATION_CONFLICT:
                marker.unlink()
                raise ValueError('편집 중 등록 정보가 변경되었습니다.')
        else:
            state = prepare_retry(root, marker, request)
        if state == REGISTRATION_BEFORE:
            try:
                submit_registration(root, request)
            except Exception as exc:
                # 응답 유실 또는 발행 중단 후에는 새 세대의 실제 변경 행으로 완료를 판정한다.
                if not published(root, request):
                    cause = exc.__cause__
                    rejected = (isinstance(cause, HTTPError) and cause.code in (400, 401, 403, 409, 413, 422)
                                or isinstance(exc, subprocess.CalledProcessError) and exc.returncode == 3)
                    if initial and rejected:
                        marker.unlink()
                        raise ValueError('DB 등록 거절') from exc
                    raise
            if not published(root, request):
                raise ValueError('등록 원장 발행 대기 중')
        marker.unlink()
        sync_directory(marker.parent)
    except RegistrationPending:
        raise
    except Exception as exc:
        if initial and not marker.exists() and isinstance(exc, ValueError):
            raise
        raise RegistrationPending('등록 반영 확인 대기 중입니다. 원본과 잠금을 유지하고 동기화 시 재확인합니다.') from exc


def recover_registration(root):
    root = Path(root).resolve()
    if not (root / DELIVERY_DIRECTORY / PENDING_FILENAME).exists():
        return False
    with registration_lock(root) as marker:
        if not marker.exists():
            return False
        finish_registration(root, marker)
        return True


def commit_registration(files):
    for edit, raw in files.items():
        if isinstance(edit, RegistrationEdit):
            edit.write_bytes(raw)


def physical_files(files):
    return {path:value for path,value in files.items() if not isinstance(path, RegistrationEdit)}
