"""Git 초기 설정과 운영 설정의 3자 비교 후보를 준비한다.

후보는 소유자 전용 운영 홈에만 기록한다. 실제 config.yaml 교체나 서버
재시작은 수행하지 않으며, 나중에 적용하려면 현재 파일을 다시 대조해야 한다.
"""
import fcntl
import json
import math
import os
from pathlib import Path
import re
import stat

import yaml

from workflow.domains.hermes_agent.runtime_home import (
    DEFAULTS, MANAGED_FILE, MAX_BYTES, STATE_FILE, _digest, _ensure_baseline,
    _read_regular, _validate_runtime_policy_bytes, _write_new,
)

_MISSING = object()


def _load_config(raw):
    class UniqueLoader(yaml.SafeLoader):
        pass
    def mapping(loader, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in result:
                raise ValueError('설정에 중복되거나 잘못된 키가 있습니다.')
            result[key] = loader.construct_object(value_node, deep=deep)
        return result
    UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, mapping)
    try:
        value = yaml.load(raw, Loader=UniqueLoader)
    except (yaml.YAMLError, UnicodeError, RecursionError):
        raise ValueError('설정 YAML을 읽을 수 없습니다.') from None
    remaining = [100000]
    active = set()
    def validate(item, depth):
        remaining[0] -= 1
        if remaining[0] < 0 or depth > 64:
            raise ValueError('설정의 구조가 너무 큽니다.')
        if isinstance(item, (dict, list)):
            if id(item) in active:
                raise ValueError('설정의 순환 참조는 허용되지 않습니다.')
            active.add(id(item))
            try:
                children = item.values() if isinstance(item, dict) else item
                for child in children:
                    validate(child, depth + 1)
            finally:
                active.remove(id(item))
        elif type(item) not in (str, int, float, bool, type(None)) or (type(item) is float and not math.isfinite(item)):
            raise ValueError('지원하지 않는 설정 값입니다.')
    if not isinstance(value, dict):
        raise ValueError('최상위 설정은 객체여야 합니다.')
    validate(value, 0)
    return value


def _same(a, b):
    if a is _MISSING or b is _MISSING:
        return a is b
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(a[key], b[key]) for key in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def _merge(base, current, desired, path, changes, conflicts):
    if all(isinstance(item, dict) for item in (base, current, desired)):
        merged = {}
        for key in sorted(base.keys() | current.keys() | desired.keys()):
            item = _merge(base.get(key, _MISSING), current.get(key, _MISSING), desired.get(key, _MISSING),
                          (*path, key), changes, conflicts)
            if item is not _MISSING:
                merged[key] = item
        return merged
    if _same(current, base):
        if not _same(current, desired):
            changes.append(list(path))
        return desired
    if _same(desired, base) or _same(current, desired):
        return current
    conflicts.append(list(path))
    return current


def preview_config_update(home, defaults=DEFAULTS, *, _selection_revision_locked=None):
    """파일 내용을 노출하지 않고 3자 병합 후보 또는 충돌 경로를 반환한다."""
    home = Path(home)
    info = home.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise ValueError('Hermes 운영 홈 권한 오류')
    lock = os.open(home / '.slime-defaults.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        info = os.fstat(lock)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) & 0o077 or info.st_nlink != 1):
            raise ValueError('Hermes 설정 잠금 파일 오류')
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = _read_regular(home / MANAGED_FILE)
        desired = _read_regular(Path(defaults) / MANAGED_FILE)
        raw_state = _read_regular(home / STATE_FILE)
        if current is None or desired is None or raw_state is None:
            return {'state': 'blocked', 'reason': 'missing_config_or_tracking'}
        try:
            state = json.loads(raw_state)
        except (ValueError, UnicodeError):
            return {'state': 'blocked', 'reason': 'invalid_tracking'}
        if (not isinstance(state, dict) or set(state) != {'version', 'sha256'}
                or type(state['version']) is not int or state['version'] != 1
                or not isinstance(state['sha256'], str) or not re.fullmatch(r'[0-9a-f]{64}', state['sha256'])):
            return {'state': 'blocked', 'reason': 'invalid_tracking'}
        baseline_dir = home / '.slime-baselines'
        if not baseline_dir.exists() and not baseline_dir.is_symlink() and _digest(current) == state['sha256']:
            _ensure_baseline(home, current)
        try:
            info = baseline_dir.lstat()
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                    or stat.S_IMODE(info.st_mode) & 0o077):
                raise ValueError('Hermes 기준본 디렉터리 오류')
            base = _read_regular(baseline_dir / (state['sha256'] + '.bin'))
        except FileNotFoundError:
            base = None
        if base is None and _digest(current) == state['sha256']:
            _ensure_baseline(home, current)
            base = current
        if base is None or _digest(base) != state['sha256']:
            return {'state': 'blocked', 'reason': 'baseline_unavailable'}
        try:
            base_obj, current_obj, desired_obj = map(_load_config, (base, current, desired))
            changes, conflicts = [], []
            merged = _merge(base_obj, current_obj, desired_obj, (), changes, conflicts)
        except (ValueError, TypeError, RecursionError):
            return {'state': 'blocked', 'reason': 'invalid_yaml'}
        common = {'base_sha256': _digest(base), 'current_sha256': _digest(current),
                  'desired_sha256': _digest(desired)}
        if len(changes) + len(conflicts) > 1024:
            return {'state': 'blocked', 'reason': 'too_many_changed_paths', **common}
        if _same(base_obj, desired_obj):
            return {'state': 'unchanged', 'reason': 'no_upstream_change', 'applied': False, **common}
        if conflicts:
            return {'state': 'conflict', 'paths': conflicts, **common}
        candidate = yaml.safe_dump(merged, allow_unicode=True, sort_keys=True).encode('utf-8')
        if len(candidate) > MAX_BYTES:
            return {'state': 'blocked', 'reason': 'candidate_too_large', **common}
        try:
            _validate_runtime_policy_bytes(candidate)
        except ValueError:
            return {'state': 'blocked', 'reason': 'candidate_policy_invalid', **common}
        proposals = home / '.slime-config-proposals'
        proposals.mkdir(mode=0o700, exist_ok=True)
        info = proposals.lstat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) & 0o077):
            raise ValueError('Hermes 설정 후보 디렉터리 오류')
        candidate_id = _digest(candidate)
        candidate_path = proposals / (candidate_id + '.yaml')
        try:
            _write_new(candidate_path, candidate)
        except FileExistsError:
            if _read_regular(candidate_path) != candidate:
                raise ValueError('Hermes 설정 후보가 변경되었습니다.') from None
        result = {'state': 'prepared', 'candidate_sha256': candidate_id,
                  'updated_paths': changes, 'applied': False, **common}
        if _selection_revision_locked is not None:
            result['selection_revision'] = _selection_revision_locked(home)
        return result
    finally:
        os.close(lock)
