"""검토한 설정 후보를 다음 기동에 선택한다. 운영 원본은 수정하지 않는다."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import tempfile
import uuid

import yaml

from workflow.domains.hermes_agent.independent_config_reconcile import _load_config, _merge, _same, preview_config_update
from workflow.domains.hermes_agent.runtime_home import (
    DEFAULTS, MANAGED_FILE, MAX_BYTES, STATE_FILE, _digest, _read_regular,
    _validate_runtime_policy_bytes, _write_new,
)

SELECTION_FILE = '.slime-config-selection.json'
REQUIRED_FILE = '.slime-config-selection-required'
_REQUIRED_BYTES = b'slime-hermes-config-selection-v1\n'
_HASH = re.compile(r'[a-f0-9]{64}')
_FIELDS = {'version', 'base_sha256', 'current_sha256', 'desired_sha256', 'candidate_sha256'}
_FIELDS_V2 = _FIELDS | {'selection_id'}
_BACKUP_FIELDS = {'version', 'selection_id', 'kind', 'current_sha256', 'backup_sha256'}
_CLEARED_FIELDS = {'version', 'state', 'cleared_sha256'}


@contextmanager
def _locked_home(home):
    home = Path(home)
    info = home.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise ValueError('Hermes 운영 홈 권한 오류')
    fd = os.open(home / '.slime-defaults.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) & 0o077 or info.st_nlink != 1):
            raise ValueError('Hermes 설정 잠금 파일 오류')
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield home
    finally:
        os.close(fd)


def _private_directory(path):
    info = Path(path).lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise ValueError('Hermes 설정 저장 디렉터리 오류')


def _private_read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid() or info.st_nlink != 1
                or stat.S_IMODE(info.st_mode) & 0o077 or info.st_size > MAX_BYTES):
            raise ValueError('Hermes 설정 저장 파일 오류')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError('Hermes 설정 저장 파일 크기 오류')
        return data
    finally:
        os.close(fd)


def _selection(raw):
    try:
        record = json.loads(raw)
    except (ValueError, UnicodeError, TypeError):
        raise ValueError('Hermes 설정 선택 기록 오류') from None
    if not isinstance(record, dict) or type(record.get('version')) is not int:
        raise ValueError('Hermes 설정 선택 기록 형식 오류')
    if ((set(record) == _FIELDS and record['version'] == 1)
            or (set(record) == _FIELDS_V2 and record['version'] == 2
                and isinstance(record['selection_id'], str) and re.fullmatch(r'[a-f0-9]{32}', record['selection_id']))):
        if any(not isinstance(record[key], str) or not _HASH.fullmatch(record[key]) for key in _FIELDS - {'version'}):
            raise ValueError('Hermes 설정 선택 기록 형식 오류')
    elif set(record) == _BACKUP_FIELDS and record['version'] == 3:
        if (record['kind'] != 'backup' or not isinstance(record['selection_id'], str)
                or not re.fullmatch(r'[a-f0-9]{32}', record['selection_id'])
                or any(not isinstance(record[key], str) or not _HASH.fullmatch(record[key])
                       for key in ('current_sha256', 'backup_sha256'))):
            raise ValueError('Hermes 설정 백업 선택 기록 형식 오류')
    elif set(record) == _CLEARED_FIELDS and record['version'] == 1:
        if record['state'] != 'original' or not isinstance(record['cleared_sha256'], str) or not _HASH.fullmatch(record['cleared_sha256']):
            raise ValueError('Hermes 설정 선택 철회 기록 형식 오류')
    else:
        raise ValueError('Hermes 설정 선택 기록 형식 오류')
    canonical = (json.dumps(record, sort_keys=True, separators=(',', ':')) + '\n').encode()
    if canonical != raw:
        raise ValueError('Hermes 설정 선택 기록이 표준 형식과 다릅니다.')
    return record


def _sync_home(home):
    fd = os.open(home, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _required_exists(home):
    try:
        raw = _private_read(home / REQUIRED_FILE)
    except FileNotFoundError:
        return False
    if raw != _REQUIRED_BYTES:
        raise ValueError('Hermes 설정 선택 보호 기록 오류')
    return True


def _selection_revision_locked(home):
    """설정 잠금을 보유한 호출자에게 검증된 선택 기록의 버전을 반환한다."""
    required_exists = _required_exists(home)
    try:
        raw = _private_read(home / SELECTION_FILE)
    except FileNotFoundError:
        if required_exists:
            raise ValueError('Hermes 설정 선택 기록이 누락되었습니다.') from None
        return None
    _selection(raw)
    return _digest(raw)


def preview_config_candidate(home, defaults=DEFAULTS):
    """병합 후보와 선택 시 비교할 선택 기록 버전을 함께 조회한다."""
    return preview_config_update(home, defaults, _selection_revision_locked=_selection_revision_locked)


def _ensure_required(home):
    path = home / REQUIRED_FILE
    try:
        _write_new(path, _REQUIRED_BYTES)
    except FileExistsError:
        if _private_read(path) != _REQUIRED_BYTES:
            raise ValueError('Hermes 설정 선택 보호 기록 오류') from None
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    _sync_home(home)


def _replace_selection(home, data):
    fd, temporary = tempfile.mkstemp(prefix='.slime-selection-', suffix='.tmp', dir=home)
    try:
        os.fchmod(fd, 0o600)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, home / SELECTION_FILE)
        _sync_home(home)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def _validated_candidate(home, defaults, selection):
    current = _read_regular(home / MANAGED_FILE)
    desired = _read_regular(Path(defaults) / MANAGED_FILE)
    state_raw = _read_regular(home / STATE_FILE)
    try:
        state = json.loads(state_raw) if state_raw is not None else None
    except (ValueError, UnicodeError):
        state = None
    if (current is None or desired is None or not isinstance(state, dict)
            or set(state) != {'version', 'sha256'} or type(state['version']) is not int or state['version'] != 1
            or state['sha256'] != selection['base_sha256'] or _digest(current) != selection['current_sha256']
            or _digest(desired) != selection['desired_sha256']):
        raise ValueError('Hermes 설정 선택 후 원본 또는 템플릿이 변경되었습니다.')
    baseline_dir, proposals = home / '.slime-baselines', home / '.slime-config-proposals'
    _private_directory(baseline_dir)
    _private_directory(proposals)
    baseline = _private_read(baseline_dir / (selection['base_sha256'] + '.bin'))
    candidate = _private_read(proposals / (selection['candidate_sha256'] + '.yaml'))
    if _digest(baseline) != selection['base_sha256'] or _digest(candidate) != selection['candidate_sha256']:
        raise ValueError('Hermes 설정 기준본 또는 후보가 변경되었습니다.')
    base_obj, current_obj, desired_obj = map(_load_config, (baseline, current, desired))
    changes, conflicts = [], []
    merged = _merge(base_obj, current_obj, desired_obj, (), changes, conflicts)
    if conflicts or len(changes) > 1024 or _same(base_obj, desired_obj):
        raise ValueError('Hermes 설정 후보를 다시 확인할 수 없습니다.')
    recomputed = yaml.safe_dump(merged, allow_unicode=True, sort_keys=True).encode('utf-8')
    if recomputed != candidate:
        raise ValueError('Hermes 설정 후보가 3자 비교 결과와 다릅니다.')
    _validate_runtime_policy_bytes(candidate)
    return candidate


def _stable_original(home):
    path = home / MANAGED_FILE
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_uid != os.geteuid() or before.st_size > MAX_BYTES:
            raise ValueError('Hermes 운영 설정 파일 오류')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(MAX_BYTES + 1)
        after = os.fstat(fd)
        current = path.lstat()
        def identity(info):
            return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        if (len(data) > MAX_BYTES or len(data) != before.st_size or identity(before) != identity(after) or identity(after) != identity(current)
                or not stat.S_ISREG(current.st_mode)):
            raise ValueError('Hermes 운영 설정을 읽는 중 변경되었습니다.')
        return data
    finally:
        os.close(fd)


def create_config_backup(home):
    """현재 운영 설정 바이트를 별도 소유자 전용 파일로 보존한다."""
    with _locked_home(home) as home:
        original = _stable_original(home)
        directory = home / '.slime-config-backups'
        directory.mkdir(mode=0o700, exist_ok=True)
        _private_directory(directory)
        _sync_home(home)
        digest = _digest(original)
        path = directory / (digest + '.yaml')
        try:
            _write_new(path, original)
            duplicate = False
        except FileExistsError:
            if _private_read(path) != original:
                raise ValueError('기존 Hermes 설정 백업이 다릅니다.') from None
            backup_fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                os.fsync(backup_fd)
            finally:
                os.close(backup_fd)
            descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
            duplicate = True
        return {'state': 'backed_up', 'backup_sha256': digest, 'source_sha256': digest, 'duplicate': duplicate}


def preview_config_backup(home, backup_sha256):
    """현재 원본과 백업의 차이 경로만 반환하며 설정값은 노출하지 않는다."""
    if not isinstance(backup_sha256, str) or not _HASH.fullmatch(backup_sha256):
        raise ValueError('Hermes 설정 백업 해시 형식 오류')
    with _locked_home(home) as home:
        selection_revision = _selection_revision_locked(home)
        current = _stable_original(home)
        directory = home / '.slime-config-backups'
        _private_directory(directory)
        backup = _private_read(directory / (backup_sha256 + '.yaml'))
        if _digest(backup) != backup_sha256:
            raise ValueError('Hermes 설정 백업이 변경되었습니다.')
        try:
            target = _load_config(backup)
            _validate_runtime_policy_bytes(backup)
        except ValueError:
            return {'state': 'blocked', 'reason': 'backup_policy_invalid',
                    'backup_sha256': backup_sha256, 'current_sha256': _digest(current),
                    'selection_revision': selection_revision}
        try:
            source = _load_config(current)
        except ValueError:
            return {'state': 'prepared', 'current_format': 'invalid', 'changed_paths': None,
                    'backup_sha256': backup_sha256, 'current_sha256': _digest(current),
                    'selection_revision': selection_revision}
        changed = []
        def compare(left, right, path):
            if len(changed) > 1024:
                return
            if _same(left, right):
                return
            if isinstance(left, dict) and isinstance(right, dict):
                for key in sorted(left.keys() | right.keys()):
                    if key not in left or key not in right:
                        changed.append([*path, key])
                    else:
                        compare(left[key], right[key], (*path, key))
                return
            changed.append(list(path))
        compare(source, target, ())
        if len(changed) > 1024:
            return {'state': 'blocked', 'reason': 'too_many_changed_paths',
                    'backup_sha256': backup_sha256, 'current_sha256': _digest(current),
                    'selection_revision': selection_revision}
        return {'state': 'prepared', 'current_format': 'valid', 'changed_paths': changed,
                'backup_sha256': backup_sha256, 'current_sha256': _digest(current),
                'selection_revision': selection_revision}


def _validated_backup(home, selection):
    current = _stable_original(home)
    if _digest(current) != selection['current_sha256']:
        raise ValueError('Hermes 백업 선택 후 운영 설정이 변경되었습니다.')
    directory = home / '.slime-config-backups'
    _private_directory(directory)
    backup = _private_read(directory / (selection['backup_sha256'] + '.yaml'))
    if _digest(backup) != selection['backup_sha256']:
        raise ValueError('Hermes 설정 백업이 변경되었습니다.')
    _load_config(backup)
    _validate_runtime_policy_bytes(backup)
    return backup


def select_config_backup(home, backup_sha256, expected_current_sha256, expected_selection_revision):
    """지정 백업을 다음 기동에 선택한다. 현재 운영 원본은 변경하지 않는다."""
    if (not isinstance(backup_sha256, str) or not _HASH.fullmatch(backup_sha256)
            or not isinstance(expected_current_sha256, str) or not _HASH.fullmatch(expected_current_sha256)
            or (expected_selection_revision is not None and
                (not isinstance(expected_selection_revision, str) or not _HASH.fullmatch(expected_selection_revision)))):
        raise ValueError('Hermes 설정 백업 해시 형식 오류')
    expected = {'backup_sha256': backup_sha256, 'current_sha256': expected_current_sha256}
    with _locked_home(home) as home:
        _validated_backup(home, expected)
        path = home / SELECTION_FILE
        required_exists = _required_exists(home)
        try:
            existing = _private_read(path)
        except FileNotFoundError:
            existing = None
        if existing is None and required_exists:
            raise ValueError('Hermes 설정 선택 기록이 누락되어 백업 선택을 차단합니다.')
        if existing is not None:
            _selection(existing)
        if (None if existing is None else _digest(existing)) != expected_selection_revision:
            raise ValueError('Hermes 설정 선택이 비교 후 변경되었습니다. 다시 비교하세요.')
        _ensure_required(home)
        if existing is not None:
            previous = _selection(existing)
            if set(previous) == _BACKUP_FIELDS and all(previous[key] == expected[key] for key in expected):
                _sync_home(home)
                return {'state': 'selected', 'duplicate': True, 'selection_sha256': _digest(existing)}
            if previous.get('state') != 'original':
                raise ValueError('이미 다른 Hermes 설정 후보가 선택되었습니다.')
        record = {'version': 3, 'selection_id': uuid.uuid4().hex, 'kind': 'backup', **expected}
        encoded = (json.dumps(record, sort_keys=True, separators=(',', ':')) + '\n').encode()
        if existing is None:
            _write_new(path, encoded)
        else:
            _replace_selection(home, encoded)
        return {'state': 'selected', 'duplicate': False, 'selection_sha256': _digest(encoded)}


def select_config_candidate(home, expected, expected_selection_revision, defaults=DEFAULTS):
    """후보와 미리 확인한 선택 기록이 유지된 경우에만 다음 기동에 선택한다."""
    required = _FIELDS - {'version'}
    if (not isinstance(expected, dict) or set(expected) != required
            or any(not isinstance(value, str) or not _HASH.fullmatch(value) for value in expected.values())
            or (expected_selection_revision is not None and
                (not isinstance(expected_selection_revision, str) or not _HASH.fullmatch(expected_selection_revision)))):
        raise ValueError('Hermes 설정 후보 해시 형식 오류')
    preview = preview_config_update(home, defaults)
    if preview.get('state') != 'prepared' or any(preview.get(key) != expected[key] for key in required):
        raise ValueError('Hermes 설정 후보 또는 원본이 변경되었습니다.')
    with _locked_home(home) as home:
        _validated_candidate(home, defaults, expected)
        path = home / SELECTION_FILE
        required_exists = _required_exists(home)
        try:
            existing = _private_read(path)
        except FileNotFoundError:
            existing = None
        if existing is None and required_exists:
            raise ValueError('Hermes 설정 선택 기록이 누락되어 새 선택을 차단합니다.')
        if existing is not None:
            _selection(existing)
        if (None if existing is None else _digest(existing)) != expected_selection_revision:
            raise ValueError('Hermes 설정 선택이 비교 후 변경되었습니다. 다시 비교하세요.')
        _ensure_required(home)
        if existing is not None:
            previous = _selection(existing)
            if set(previous) in (_FIELDS, _FIELDS_V2) and all(previous[key] == expected[key] for key in required):
                _sync_home(home)
                return {'state': 'selected', 'duplicate': True, 'selection_sha256': _digest(existing)}
            if previous.get('state') != 'original':
                raise ValueError('이미 다른 Hermes 설정 후보가 선택되었습니다.')
        record = {'version': 2, 'selection_id': uuid.uuid4().hex, **expected}
        encoded = (json.dumps(record, sort_keys=True, separators=(',', ':')) + '\n').encode()
        if existing is not None:
            _replace_selection(home, encoded)
        else:
            _write_new(path, encoded)
        return {'state': 'selected', 'duplicate': False, 'selection_sha256': _digest(encoded)}


def clear_config_selection(home, selection_sha256):
    """같은 선택만 철회한다. 현재 실행 중인 서버 설정은 변경하지 않는다."""
    if not isinstance(selection_sha256, str) or not _HASH.fullmatch(selection_sha256):
        raise ValueError('Hermes 설정 선택 해시 오류')
    with _locked_home(home) as home:
        path = home / SELECTION_FILE
        raw = _private_read(path)
        record = _selection(raw)
        _ensure_required(home)
        if record.get('state') == 'original':
            if record['cleared_sha256'] != selection_sha256:
                raise ValueError('Hermes 설정 선택이 변경되었습니다.')
            _sync_home(home)
            return {'state': 'cleared', 'duplicate': True}
        if _digest(raw) != selection_sha256:
            raise ValueError('Hermes 설정 선택이 변경되었습니다.')
        tombstone = (json.dumps({'version': 1, 'state': 'original', 'cleared_sha256': selection_sha256},
                                sort_keys=True, separators=(',', ':')) + '\n').encode()
        _replace_selection(home, tombstone)
        return {'state': 'cleared'}


def read_config_for_launch(home, defaults=DEFAULTS):
    """잠금 아래 원본 또는 검증된 선택 후보 바이트를 읽는다."""
    with _locked_home(home) as home:
        required_exists = _required_exists(home)
        try:
            raw = _private_read(home / SELECTION_FILE)
        except FileNotFoundError:
            if required_exists:
                raise ValueError('Hermes 설정 선택 기록이 누락되었습니다.') from None
            current = _read_regular(home / MANAGED_FILE)
            _validate_runtime_policy_bytes(current)
            return current, {'state': 'original'}
        _ensure_required(home)
        record = _selection(raw)
        if record.get('state') == 'original':
            current = _read_regular(home / MANAGED_FILE)
            _validate_runtime_policy_bytes(current)
            return current, {'state': 'original'}
        if record.get('kind') == 'backup':
            candidate = _validated_backup(home, record)
            return candidate, {'state': 'selected', 'source': 'backup',
                               'selection_sha256': _digest(raw), 'backup_sha256': record['backup_sha256']}
        candidate = _validated_candidate(home, defaults, record)
        return candidate, {'state': 'selected', 'selection_sha256': _digest(raw),
                           'candidate_sha256': record['candidate_sha256']}
