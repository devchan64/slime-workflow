"""에셋 원장의 등록 행을 조회하고 편집한 행만 에셋 서비스 트랜잭션에 전달한다."""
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
import yaml

from workflow.common.strict_yaml import load_unique_mapping


class RegistrationLoader(yaml.CSafeLoader):
    pass


RegistrationLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, load_unique_mapping)

SERVICE_ROOT = Path(__file__).resolve().parents[3] / 'slime-assets'


@lru_cache(maxsize=3)
def catalog_bytes(root, generation):
    result = subprocess.run([sys.executable, '-m', 'asset_service.registrations', str(root)],
                            cwd=SERVICE_ROOT, check=True, capture_output=True)
    records = json.loads(result.stdout)
    return yaml.dump(records, Dumper=yaml.CSafeDumper, allow_unicode=True, sort_keys=False).encode()


def registration_bytes(root):
    root = Path(root).resolve()
    manifest = root / 'ledger/manifest.yaml'
    return catalog_bytes(root, manifest.read_bytes())


def registration_changes(before, after):
    def by_path(raw):
        items = yaml.load(raw, Loader=RegistrationLoader)['assets']
        indexed = {item['path']:item for item in items}
        if len(items) != len(indexed):
            raise ValueError('에셋 경로 중복')
        return indexed
    old, new = by_path(before), by_path(after)
    changed = sorted(path for path in old.keys() | new.keys() if old.get(path) != new.get(path))
    return {'before':[old[p] for p in changed if p in old], 'after':[new[p] for p in changed if p in new]}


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
        return self.root / 'ledger/manifest.yaml'

    def is_symlink(self):
        return self.resolve().is_symlink()

    def exists(self):
        return self.resolve().is_file()

    def is_file(self):
        return self.exists()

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
        if changes['before'] or changes['after']:
            with registration_lock(self.root) as marker:
                if marker.exists():
                    finish_registration(self.root, marker)
                request = dict(changes, manifest=sha256(self.resolve().read_bytes()).hexdigest())
                save_pending(marker, request)
                finish_registration(self.root, marker, initial=True)
        self.original = raw


class RegistrationPending(RuntimeError):
    """커밋 가능성이 있어 원본과 잠금을 단독으로 복원하면 안 된다."""


@contextmanager
def registration_lock(root):
    state = root/'.local/content-ledger'
    if state.resolve() != state:
        raise ValueError('등록 전달 경로 오류')
    state.mkdir(parents=True, exist_ok=True)
    with (state/'registration.lock').open('a') as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        marker = state/'registration-pending.json'
        if marker.is_symlink():
            raise ValueError('등록 전달 링크 거절')
        yield marker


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


def published(root, request):
    rows = yaml.load(registration_bytes(root), Loader=RegistrationLoader)['assets']
    actual = {row['path']: row for row in rows}
    expected = {row['path']: row for row in request['after']}
    paths = expected.keys() | {row['path'] for row in request['before']}
    return all(actual.get(path) == expected.get(path) for path in paths)


def submit_registration(root, request):
    if os.environ.get('SLIME_CONTENT_SERVICE_ORIGIN') and os.environ.get('SLIME_CONTENT_STORAGE') == 'database':
        from workflow.domains.map_assets.database_client import execute_content_api_request
        execute_content_api_request('POST', '/internal/v1/content/registrations', request)
    else:
        if root != SERVICE_ROOT:
            raise ValueError('등록 정보 저장소 오류')
        interpreter = SERVICE_ROOT / '.local/venvs/asset-service/bin/python'
        subprocess.run([str(interpreter), '-m', 'asset_service.registration_store'],
                       cwd=SERVICE_ROOT, check=True, input=json.dumps(request).encode())


def finish_registration(root, marker, *, initial=False):
    try:
        request = json.loads(marker.read_bytes())
        if not published(root, request):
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
    except Exception as exc:
        if initial and not marker.exists() and isinstance(exc, ValueError):
            raise
        raise RegistrationPending('등록 반영 확인 대기 중입니다. 원본과 잠금을 유지하고 동기화 시 재확인합니다.') from exc


def recover_registration(root):
    root = Path(root).resolve()
    if not (root/'.local/content-ledger/registration-pending.json').exists():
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
