"""검토한 설정 후보를 다음 기동에 선택한다. 운영 원본은 수정하지 않는다."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import uuid

import yaml

from workflow.domains.hermes_agent.independent_config_reconcile import _load_config, _merge, _same, preview_config_update
from workflow.domains.hermes_agent.runtime_home import (
    DEFAULTS, MANAGED_FILE, MAX_BYTES, STATE_FILE, _digest, _read_regular,
    _staged_config_file, _validate_runtime_policy_bytes, _write_new,
)

SELECTION_TEMPORARY_PREFIX = '.slime-selection-'
SELECTION_TEMPORARY_SUFFIX = '.tmp'
SELECTION_STATE_KEY = 'state'
SELECTION_KIND_KEY = 'kind'
SELECTION_SOURCE_KEY = 'source'
BACKUP_DIGEST_KEY = 'backup_sha256'
CANDIDATE_DIGEST_KEY = 'candidate_sha256'
CANDIDATE_SELECTION_VERSION = 2
BACKUP_SELECTION_VERSION = 3
CONFIG_STATE_ORIGINAL = 'original'
CONFIG_STATE_SELECTED = 'selected'
CONFIG_STATE_PREPARED = 'prepared'
CONFIG_STATE_CLEARED = 'cleared'
CONFIG_SOURCE_BACKUP = 'backup'
SELECTION_FILE = '.slime-config-selection.json'
REQUIRED_FILE = '.slime-config-selection-required'
_REQUIRED_BYTES = b'slime-hermes-config-selection-v1\n'
SELECTION_DIGEST_PATTERN = re.compile(r'[a-f0-9]{64}')
SELECTION_IDENTIFIER_PATTERN = re.compile(r'[a-f0-9]{32}')
SELECTION_VERSION_KEY = 'version'
SELECTION_IDENTIFIER_KEY = 'selection_id'
CURRENT_DIGEST_KEY = 'current_sha256'
CLEARED_DIGEST_KEY = 'cleared_sha256'
LEGACY_SELECTION_VERSION = 1
CLEARED_SELECTION_VERSION = 1
CANDIDATE_DIGEST_FIELDS = {'base_sha256', CURRENT_DIGEST_KEY, 'desired_sha256', CANDIDATE_DIGEST_KEY}
LEGACY_SELECTION_FIELDS = CANDIDATE_DIGEST_FIELDS | {SELECTION_VERSION_KEY}
CANDIDATE_SELECTION_FIELDS = LEGACY_SELECTION_FIELDS | {SELECTION_IDENTIFIER_KEY}
BACKUP_DIGEST_FIELDS = {CURRENT_DIGEST_KEY, BACKUP_DIGEST_KEY}
BACKUP_SELECTION_FIELDS = BACKUP_DIGEST_FIELDS | {SELECTION_VERSION_KEY, SELECTION_IDENTIFIER_KEY, SELECTION_KIND_KEY}
CLEARED_SELECTION_FIELDS = {SELECTION_VERSION_KEY, SELECTION_STATE_KEY, CLEARED_DIGEST_KEY}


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


def _encode_selection_record(config_selection_record: dict) -> bytes:
    """선택 리비전은 기록 바이트에서 계산하므로 키 순서와 마지막 줄바꿈을 고정한다."""
    return (json.dumps(config_selection_record, sort_keys=True, separators=(',', ':')) + '\n').encode()


def _valid_selection_digest(selection_digest_value) -> bool:
    return isinstance(selection_digest_value, str) and SELECTION_DIGEST_PATTERN.fullmatch(selection_digest_value) is not None


def _valid_selection_identifier(selection_record_data: dict) -> bool:
    saved_selection_id = selection_record_data.get(SELECTION_IDENTIFIER_KEY)
    return isinstance(saved_selection_id, str) and SELECTION_IDENTIFIER_PATTERN.fullmatch(saved_selection_id) is not None


def _decode_selection_record(encoded_selection_bytes: bytes) -> dict:
    """구버전 후보는 ID 없이 읽되, 모든 형식에서 정의된 필드와 표준 직렬화만 허용한다."""
    try:
        saved_selection_record = json.loads(encoded_selection_bytes)
    except (ValueError, UnicodeError, TypeError):
        raise ValueError('Hermes 설정 선택 기록 오류') from None
    if not isinstance(saved_selection_record, dict):
        raise ValueError('Hermes 설정 선택 기록 형식 오류')
    saved_selection_version = saved_selection_record.get(SELECTION_VERSION_KEY)
    if type(saved_selection_version) is not int:
        raise ValueError('Hermes 설정 선택 기록 형식 오류')
    saved_record_fields = set(saved_selection_record)
    is_legacy_candidate = saved_record_fields == LEGACY_SELECTION_FIELDS and saved_selection_version == LEGACY_SELECTION_VERSION
    is_current_candidate = (
        saved_record_fields == CANDIDATE_SELECTION_FIELDS
        and saved_selection_version == CANDIDATE_SELECTION_VERSION
        and _valid_selection_identifier(saved_selection_record)
    )
    if is_legacy_candidate or is_current_candidate:
        if not all(_valid_selection_digest(saved_selection_record[key]) for key in CANDIDATE_DIGEST_FIELDS):
            raise ValueError('Hermes 설정 선택 기록 형식 오류')
    elif saved_record_fields == BACKUP_SELECTION_FIELDS and saved_selection_version == BACKUP_SELECTION_VERSION:
        if (
            saved_selection_record[SELECTION_KIND_KEY] != CONFIG_SOURCE_BACKUP
            or not _valid_selection_identifier(saved_selection_record)
            or not all(_valid_selection_digest(saved_selection_record[key]) for key in BACKUP_DIGEST_FIELDS)
        ):
            raise ValueError('Hermes 설정 백업 선택 기록 형식 오류')
    elif saved_record_fields == CLEARED_SELECTION_FIELDS and saved_selection_version == CLEARED_SELECTION_VERSION:
        if (
            saved_selection_record[SELECTION_STATE_KEY] != CONFIG_STATE_ORIGINAL
            or not _valid_selection_digest(saved_selection_record[CLEARED_DIGEST_KEY])
        ):
            raise ValueError('Hermes 설정 선택 철회 기록 형식 오류')
    else:
        raise ValueError('Hermes 설정 선택 기록 형식 오류')
    if _encode_selection_record(saved_selection_record) != encoded_selection_bytes:
        raise ValueError('Hermes 설정 선택 기록이 표준 형식과 다릅니다.')
    return saved_selection_record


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


def _read_guarded_selection(locked_config_home: Path, missing_record_message: str) -> bytes | None:
    """호출자가 홈 잠금을 보유해야 한다. 보호 기록 없이 선택 파일도 없는 경우만 None이다."""
    selection_record_required = _required_exists(locked_config_home)
    try:
        return _private_read(locked_config_home / SELECTION_FILE)
    except FileNotFoundError:
        if selection_record_required:
            raise ValueError(missing_record_message) from None
        return None


def _selection_revision_locked(home):
    """미리보기는 보호 기록을 새로 만들지 않고 선택 파일의 형식과 버전만 확인한다."""
    saved_selection_bytes = _read_guarded_selection(home, 'Hermes 설정 선택 기록이 누락되었습니다.')
    if saved_selection_bytes is None:
        return None
    _decode_selection_record(saved_selection_bytes)
    return _digest(saved_selection_bytes)


def _prepare_selection_update(locked_config_home, expected_selection_revision, missing_record_message):
    """미리보기 이후 변경이 없을 때만 보호 기록을 고정한다. 첫 저장이 실패해도 누락을 감지한다."""
    saved_selection_bytes = _read_guarded_selection(locked_config_home, missing_record_message)
    previous_selection_record = None
    current_selection_revision = None
    if saved_selection_bytes is not None:
        previous_selection_record = _decode_selection_record(saved_selection_bytes)
        current_selection_revision = _digest(saved_selection_bytes)
    if current_selection_revision != expected_selection_revision:
        raise ValueError('Hermes 설정 선택이 비교 후 변경되었습니다. 다시 비교하세요.')
    _ensure_required(locked_config_home)
    return previous_selection_record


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


def _replace_selection(locked_config_home, encoded_selection_bytes):
    with _staged_config_file(
        locked_config_home, encoded_selection_bytes, SELECTION_TEMPORARY_PREFIX, SELECTION_TEMPORARY_SUFFIX
    ) as temporary_file_path:
        os.replace(temporary_file_path, locked_config_home / SELECTION_FILE)
        _sync_home(locked_config_home)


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
    candidate = _private_read(proposals / (selection[CANDIDATE_DIGEST_KEY] + '.yaml'))
    if _digest(baseline) != selection['base_sha256'] or _digest(candidate) != selection[CANDIDATE_DIGEST_KEY]:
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
    if not _valid_selection_digest(backup_sha256):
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
            return {'state': CONFIG_STATE_PREPARED, 'current_format': 'invalid', 'changed_paths': None,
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
        return {'state': CONFIG_STATE_PREPARED, 'current_format': 'valid', 'changed_paths': changed,
                'backup_sha256': backup_sha256, 'current_sha256': _digest(current),
                'selection_revision': selection_revision}


def _validated_backup(home, selection):
    current = _stable_original(home)
    if _digest(current) != selection['current_sha256']:
        raise ValueError('Hermes 백업 선택 후 운영 설정이 변경되었습니다.')
    directory = home / '.slime-config-backups'
    _private_directory(directory)
    backup = _private_read(directory / (selection[BACKUP_DIGEST_KEY] + '.yaml'))
    if _digest(backup) != selection[BACKUP_DIGEST_KEY]:
        raise ValueError('Hermes 설정 백업이 변경되었습니다.')
    _load_config(backup)
    _validate_runtime_policy_bytes(backup)
    return backup


def _is_repeated_selection(previous_selection_record, expected_config_hashes, accepted_record_fields) -> bool:
    """같은 종류와 해시의 선택만 재시도다. 다른 선택은 먼저 철회해야 한다."""
    if previous_selection_record is None or previous_selection_record.get(SELECTION_STATE_KEY) == CONFIG_STATE_ORIGINAL:
        return False
    if set(previous_selection_record) in accepted_record_fields and all(
        previous_selection_record[hash_field_name] == expected_hash_value
        for hash_field_name, expected_hash_value in expected_config_hashes.items()
    ):
        return True
    raise ValueError('이미 다른 Hermes 설정 후보가 선택되었습니다.')


def _store_selection_record(locked_config_home, new_selection_record, *, replace_cleared_record):
    encoded_selection_bytes = _encode_selection_record(new_selection_record)
    if replace_cleared_record:
        _replace_selection(locked_config_home, encoded_selection_bytes)
    else:
        _write_new(locked_config_home / SELECTION_FILE, encoded_selection_bytes)
    return _digest(encoded_selection_bytes)


def _save_verified_selection(locked_config_home, previous_selection_record, expected_config_hashes,
                             expected_selection_revision, *, selection_version):
    """홈 잠금 아래 재시도는 기존 ID를 유지하고 신규 선택에만 ID를 발급한다."""
    selecting_config_backup = selection_version == BACKUP_SELECTION_VERSION
    accepted_record_fields = (BACKUP_SELECTION_FIELDS,) if selecting_config_backup else (LEGACY_SELECTION_FIELDS, CANDIDATE_SELECTION_FIELDS)
    if _is_repeated_selection(previous_selection_record, expected_config_hashes, accepted_record_fields):
        _sync_home(locked_config_home)
        return {'state': CONFIG_STATE_SELECTED, 'duplicate': True, 'selection_sha256': expected_selection_revision}

    new_selection_record = {'version': selection_version, 'selection_id': uuid.uuid4().hex, **expected_config_hashes}
    if selecting_config_backup:
        new_selection_record[SELECTION_KIND_KEY] = CONFIG_SOURCE_BACKUP
    saved_selection_revision = _store_selection_record(
        locked_config_home, new_selection_record, replace_cleared_record=previous_selection_record is not None
    )
    return {'state': CONFIG_STATE_SELECTED, 'duplicate': False, 'selection_sha256': saved_selection_revision}


def select_config_backup(home, backup_sha256, expected_current_sha256, expected_selection_revision):
    """지정 백업을 다음 기동에 선택한다. 현재 운영 원본은 변경하지 않는다."""
    if (not _valid_selection_digest(backup_sha256)
            or not _valid_selection_digest(expected_current_sha256)
            or (expected_selection_revision is not None and
                (not _valid_selection_digest(expected_selection_revision)))):
        raise ValueError('Hermes 설정 백업 해시 형식 오류')
    expected = {'backup_sha256': backup_sha256, 'current_sha256': expected_current_sha256}
    with _locked_home(home) as home:
        _validated_backup(home, expected)
        previous_selection_record = _prepare_selection_update(
            home, expected_selection_revision, 'Hermes 설정 선택 기록이 누락되어 백업 선택을 차단합니다.'
        )
        return _save_verified_selection(
            home, previous_selection_record, expected, expected_selection_revision,
            selection_version=BACKUP_SELECTION_VERSION,
        )


def select_config_candidate(home, expected, expected_selection_revision, defaults=DEFAULTS):
    """후보와 미리 확인한 선택 기록이 유지된 경우에만 다음 기동에 선택한다."""
    required = CANDIDATE_DIGEST_FIELDS
    if (not isinstance(expected, dict) or set(expected) != required
            or any(not _valid_selection_digest(value) for value in expected.values())
            or (expected_selection_revision is not None and
                (not _valid_selection_digest(expected_selection_revision)))):
        raise ValueError('Hermes 설정 후보 해시 형식 오류')
    preview = preview_config_update(home, defaults)
    if preview.get(SELECTION_STATE_KEY) != CONFIG_STATE_PREPARED or any(preview.get(key) != expected[key] for key in required):
        raise ValueError('Hermes 설정 후보 또는 원본이 변경되었습니다.')
    with _locked_home(home) as home:
        _validated_candidate(home, defaults, expected)
        previous_selection_record = _prepare_selection_update(
            home, expected_selection_revision, 'Hermes 설정 선택 기록이 누락되어 새 선택을 차단합니다.'
        )
        return _save_verified_selection(
            home, previous_selection_record, expected, expected_selection_revision,
            selection_version=CANDIDATE_SELECTION_VERSION,
        )


def clear_config_selection(home, selection_sha256):
    """같은 선택만 철회한다. 현재 실행 중인 서버 설정은 변경하지 않는다."""
    if not _valid_selection_digest(selection_sha256):
        raise ValueError('Hermes 설정 선택 해시 오류')
    with _locked_home(home) as home:
        path = home / SELECTION_FILE
        raw = _private_read(path)
        record = _decode_selection_record(raw)
        _ensure_required(home)
        if record.get(SELECTION_STATE_KEY) == CONFIG_STATE_ORIGINAL:
            if record[CLEARED_DIGEST_KEY] != selection_sha256:
                raise ValueError('Hermes 설정 선택이 변경되었습니다.')
            _sync_home(home)
            return {'state': CONFIG_STATE_CLEARED, 'duplicate': True}
        if _digest(raw) != selection_sha256:
            raise ValueError('Hermes 설정 선택이 변경되었습니다.')
        cleared_selection_bytes = _encode_selection_record({
            'version': CLEARED_SELECTION_VERSION, 'state': CONFIG_STATE_ORIGINAL, 'cleared_sha256': selection_sha256,
        })
        _replace_selection(home, cleared_selection_bytes)
        return {'state': CONFIG_STATE_CLEARED}


def _read_original_config(locked_config_home: Path) -> tuple[bytes, dict]:
    original_config_bytes = _read_regular(locked_config_home / MANAGED_FILE)
    _validate_runtime_policy_bytes(original_config_bytes)
    return original_config_bytes, {'state': CONFIG_STATE_ORIGINAL}


def read_config_for_launch(home, defaults=DEFAULTS) -> tuple[bytes, dict]:
    """선택과 원본을 같은 잠금 아래 검증한다. 손상되거나 오래된 선택은 원본으로 대체하지 않는다."""
    with _locked_home(home) as locked_config_home:
        saved_selection_bytes = _read_guarded_selection(locked_config_home, 'Hermes 설정 선택 기록이 누락되었습니다.')
        if saved_selection_bytes is None:
            return _read_original_config(locked_config_home)

        # 보호 기록이 없던 구버전 선택도 이후 누락을 감지할 수 있게 한다.
        _ensure_required(locked_config_home)
        saved_selection_record = _decode_selection_record(saved_selection_bytes)
        if saved_selection_record.get(SELECTION_STATE_KEY) == CONFIG_STATE_ORIGINAL:
            return _read_original_config(locked_config_home)

        launch_selection_details = {
            'state': CONFIG_STATE_SELECTED,
            'selection_sha256': _digest(saved_selection_bytes),
        }
        if saved_selection_record.get(SELECTION_KIND_KEY) == CONFIG_SOURCE_BACKUP:
            selected_config_bytes = _validated_backup(locked_config_home, saved_selection_record)
            launch_selection_details[SELECTION_SOURCE_KEY] = CONFIG_SOURCE_BACKUP
            launch_selection_details[BACKUP_DIGEST_KEY] = saved_selection_record[BACKUP_DIGEST_KEY]
        else:
            selected_config_bytes = _validated_candidate(locked_config_home, defaults, saved_selection_record)
            launch_selection_details[CANDIDATE_DIGEST_KEY] = saved_selection_record[CANDIDATE_DIGEST_KEY]
        return selected_config_bytes, launch_selection_details
