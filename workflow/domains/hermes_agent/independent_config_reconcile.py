"""Git 초기 설정과 운영 설정의 3자 비교 후보를 준비한다.

후보는 소유자 전용 운영 홈에만 기록한다. 실제 config.yaml 교체나 서버
재시작은 수행하지 않으며, 나중에 적용하려면 현재 파일을 다시 대조해야 한다.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
import fcntl
import json
import math
import os
from pathlib import Path
import re
import stat

import yaml

from workflow.domains.hermes_agent.runtime_home import (
    CONFIG_BASELINE_DIRECTORY, CONFIG_BASELINE_SUFFIX, CONFIG_LOCK_FILENAME,
    DEFAULTS, MANAGED_FILE, MAX_BYTES, STATE_FILE, _digest, _ensure_baseline,
    _read_regular, _validate_runtime_policy_bytes, _write_new,
)

MISSING_CONFIG_VALUE = object()
CONFIG_PROPOSAL_DIRECTORY = '.slime-config-proposals'
CONFIG_PROPOSAL_SUFFIX = '.yaml'
CONFIG_STATE_PREPARED = 'prepared'
CONFIG_STATE_BLOCKED = 'blocked'
CONFIG_STATE_UNCHANGED = 'unchanged'
CONFIG_STATE_CONFLICT = 'conflict'
CONFIG_INPUT_MISSING = 'missing_config_or_tracking'
CONFIG_TRACKING_INVALID = 'invalid_tracking'
CONFIG_BASELINE_UNAVAILABLE = 'baseline_unavailable'
CONFIG_YAML_INVALID = 'invalid_yaml'
CONFIG_PATH_LIMIT_EXCEEDED = 'too_many_changed_paths'
CONFIG_TEMPLATE_UNCHANGED = 'no_upstream_change'
CONFIG_CANDIDATE_OVERSIZED = 'candidate_too_large'
CONFIG_CANDIDATE_POLICY_INVALID = 'candidate_policy_invalid'
MAX_CHANGED_PATHS = 1024
TRACKING_VERSION_KEY = 'version'
TRACKING_DIGEST_KEY = 'sha256'
TRACKING_DIGEST_PATTERN = re.compile(r'[0-9a-f]{64}')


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


def same_config_value(left_config_value, right_config_value) -> bool:
    """누락과 null, 정수와 불리언을 중첩된 목록 안에서도 구분한다."""
    if left_config_value is MISSING_CONFIG_VALUE or right_config_value is MISSING_CONFIG_VALUE:
        return left_config_value is right_config_value
    if type(left_config_value) is not type(right_config_value):
        return False
    if isinstance(left_config_value, dict):
        return left_config_value.keys() == right_config_value.keys() and all(
            same_config_value(left_config_value[key], right_config_value[key]) for key in left_config_value
        )
    if isinstance(left_config_value, list):
        return len(left_config_value) == len(right_config_value) and all(
            same_config_value(left_list_item, right_list_item)
            for left_list_item, right_list_item in zip(left_config_value, right_config_value)
        )
    return left_config_value == right_config_value


@dataclass
class ConfigMergeResult:
    """운영 값이 포함된 병합 본문은 로그나 미리보기 응답에 넣지 않는다."""
    merged_config_data: dict = field(repr=False)
    updated_config_paths: list[list[str]]
    conflicting_config_paths: list[list[str]]
    template_has_changed: bool

    def exceeds_path_limit(self) -> bool:
        return len(self.updated_config_paths) + len(self.conflicting_config_paths) > MAX_CHANGED_PATHS

    def encode_candidate_bytes(self) -> bytes:
        """미리보기와 기동 검증이 같은 순서와 인코딩으로 후보를 재현한다."""
        if self.conflicting_config_paths or self.exceeds_path_limit() or not self.template_has_changed:
            raise ValueError('Hermes 설정 후보를 다시 확인할 수 없습니다.')
        return yaml.safe_dump(self.merged_config_data, allow_unicode=True, sort_keys=True).encode('utf-8')


def merge_config_sources(baseline_config_bytes, current_config_bytes, desired_config_bytes) -> ConfigMergeResult:
    """객체는 키 단위로, 목록은 전체 값으로 비교한다. 충돌 경로에는 운영 값을 유지하되 저장은 차단한다."""
    baseline_config_data, current_config_data, desired_config_data = map(
        _load_config, (baseline_config_bytes, current_config_bytes, desired_config_bytes)
    )
    updated_config_paths = []
    conflicting_config_paths = []

    def merge_config_value(baseline_config_value, current_config_value, desired_config_value, current_key_path):
        if all(isinstance(value, dict) for value in (baseline_config_value, current_config_value, desired_config_value)):
            merged_config_object = {}
            combined_config_keys = baseline_config_value.keys() | current_config_value.keys() | desired_config_value.keys()
            for config_field_name in sorted(combined_config_keys):
                merged_field_value = merge_config_value(
                    baseline_config_value.get(config_field_name, MISSING_CONFIG_VALUE),
                    current_config_value.get(config_field_name, MISSING_CONFIG_VALUE),
                    desired_config_value.get(config_field_name, MISSING_CONFIG_VALUE),
                    (*current_key_path, config_field_name),
                )
                if merged_field_value is not MISSING_CONFIG_VALUE:
                    merged_config_object[config_field_name] = merged_field_value
            return merged_config_object

        if same_config_value(current_config_value, baseline_config_value):
            if not same_config_value(current_config_value, desired_config_value):
                updated_config_paths.append(list(current_key_path))
            return desired_config_value
        if same_config_value(desired_config_value, baseline_config_value):
            return current_config_value
        if same_config_value(current_config_value, desired_config_value):
            return current_config_value
        conflicting_config_paths.append(list(current_key_path))
        return current_config_value

    merged_config_data = merge_config_value(baseline_config_data, current_config_data, desired_config_data, ())
    return ConfigMergeResult(
        merged_config_data=merged_config_data,
        updated_config_paths=updated_config_paths,
        conflicting_config_paths=conflicting_config_paths,
        template_has_changed=not same_config_value(baseline_config_data, desired_config_data),
    )


def _require_private_directory(config_directory_path: Path, validation_error_message: str):
    directory_stat_result = config_directory_path.lstat()
    if (
        not stat.S_ISDIR(directory_stat_result.st_mode)
        or directory_stat_result.st_uid != os.geteuid()
        or stat.S_IMODE(directory_stat_result.st_mode) & 0o077
    ):
        raise ValueError(validation_error_message)


@contextmanager
def locked_config_directory(config_home_path):
    """후보 비교부터 선택 리비전 조회까지 같은 운영 홈의 변경을 직렬화한다."""
    locked_config_home = Path(config_home_path)
    _require_private_directory(locked_config_home, 'Hermes 운영 홈 권한 오류')
    config_lock_descriptor = os.open(
        locked_config_home / CONFIG_LOCK_FILENAME, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600
    )
    try:
        lock_file_stat = os.fstat(config_lock_descriptor)
        if (
            not stat.S_ISREG(lock_file_stat.st_mode)
            or lock_file_stat.st_uid != os.geteuid()
            or stat.S_IMODE(lock_file_stat.st_mode) & 0o077
            or lock_file_stat.st_nlink != 1
        ):
            raise ValueError('Hermes 설정 잠금 파일 오류')
        fcntl.flock(config_lock_descriptor, fcntl.LOCK_EX)
        yield locked_config_home
    finally:
        os.close(config_lock_descriptor)


def tracked_baseline_digest(raw_tracking_bytes: bytes | None) -> str | None:
    try:
        saved_tracking_record = json.loads(raw_tracking_bytes) if raw_tracking_bytes is not None else None
    except (ValueError, UnicodeError):
        return None
    if not isinstance(saved_tracking_record, dict) or set(saved_tracking_record) != {TRACKING_VERSION_KEY, TRACKING_DIGEST_KEY}:
        return None
    saved_tracking_version = saved_tracking_record[TRACKING_VERSION_KEY]
    saved_baseline_digest = saved_tracking_record[TRACKING_DIGEST_KEY]
    if type(saved_tracking_version) is not int or saved_tracking_version != 1:
        return None
    if not isinstance(saved_baseline_digest, str) or not TRACKING_DIGEST_PATTERN.fullmatch(saved_baseline_digest):
        return None
    return saved_baseline_digest


def _read_verified_baseline(locked_config_home, saved_baseline_digest, current_config_bytes):
    """기준본이 없을 때만 기록된 해시와 일치하는 운영 원본으로 복원한다."""
    baseline_directory_path = locked_config_home / CONFIG_BASELINE_DIRECTORY
    if not baseline_directory_path.exists() and not baseline_directory_path.is_symlink():
        if _digest(current_config_bytes) == saved_baseline_digest:
            _ensure_baseline(locked_config_home, current_config_bytes)
    try:
        _require_private_directory(baseline_directory_path, 'Hermes 기준본 디렉터리 오류')
        baseline_config_bytes = _read_regular(baseline_directory_path / (saved_baseline_digest + CONFIG_BASELINE_SUFFIX))
    except FileNotFoundError:
        baseline_config_bytes = None
    if baseline_config_bytes is None and _digest(current_config_bytes) == saved_baseline_digest:
        _ensure_baseline(locked_config_home, current_config_bytes)
        return current_config_bytes
    if baseline_config_bytes is None or _digest(baseline_config_bytes) != saved_baseline_digest:
        return None
    return baseline_config_bytes


def _store_config_candidate(locked_config_home: Path, candidate_config_bytes: bytes) -> str:
    """같은 해시 경로의 파일은 내용이 일치할 때만 재사용한다."""
    proposal_directory_path = locked_config_home / CONFIG_PROPOSAL_DIRECTORY
    proposal_directory_path.mkdir(mode=0o700, exist_ok=True)
    _require_private_directory(proposal_directory_path, 'Hermes 설정 후보 디렉터리 오류')
    candidate_config_digest = _digest(candidate_config_bytes)
    candidate_file_path = proposal_directory_path / (candidate_config_digest + CONFIG_PROPOSAL_SUFFIX)
    try:
        _write_new(candidate_file_path, candidate_config_bytes)
    except FileExistsError:
        if _read_regular(candidate_file_path) != candidate_config_bytes:
            raise ValueError('Hermes 설정 후보가 변경되었습니다.') from None
    return candidate_config_digest


def preview_config_update(home, defaults=DEFAULTS, *, _selection_revision_locked=None):
    """파일 내용을 노출하지 않고 3자 병합 후보 또는 충돌 경로를 반환한다."""
    with locked_config_directory(home) as locked_config_home:
        current_config_bytes = _read_regular(locked_config_home / MANAGED_FILE)
        desired_config_bytes = _read_regular(Path(defaults) / MANAGED_FILE)
        raw_tracking_bytes = _read_regular(locked_config_home / STATE_FILE)
        if current_config_bytes is None or desired_config_bytes is None or raw_tracking_bytes is None:
            return {'state': CONFIG_STATE_BLOCKED, 'reason': CONFIG_INPUT_MISSING}
        saved_baseline_digest = tracked_baseline_digest(raw_tracking_bytes)
        if saved_baseline_digest is None:
            return {'state': CONFIG_STATE_BLOCKED, 'reason': CONFIG_TRACKING_INVALID}
        baseline_config_bytes = _read_verified_baseline(locked_config_home, saved_baseline_digest, current_config_bytes)
        if baseline_config_bytes is None:
            return {'state': CONFIG_STATE_BLOCKED, 'reason': CONFIG_BASELINE_UNAVAILABLE}

        try:
            config_merge_result = merge_config_sources(baseline_config_bytes, current_config_bytes, desired_config_bytes)
        except (ValueError, TypeError, RecursionError):
            return {'state': CONFIG_STATE_BLOCKED, 'reason': CONFIG_YAML_INVALID}
        source_config_digests = {
            'base_sha256': saved_baseline_digest, 'current_sha256': _digest(current_config_bytes),
            'desired_sha256': _digest(desired_config_bytes),
        }
        if config_merge_result.exceeds_path_limit():
            return {'state': CONFIG_STATE_BLOCKED, 'reason': CONFIG_PATH_LIMIT_EXCEEDED, **source_config_digests}
        if not config_merge_result.template_has_changed:
            return {'state': CONFIG_STATE_UNCHANGED, 'reason': CONFIG_TEMPLATE_UNCHANGED, 'applied': False, **source_config_digests}
        if config_merge_result.conflicting_config_paths:
            return {'state': CONFIG_STATE_CONFLICT, 'paths': config_merge_result.conflicting_config_paths, **source_config_digests}

        candidate_config_bytes = config_merge_result.encode_candidate_bytes()
        if len(candidate_config_bytes) > MAX_BYTES:
            return {'state': CONFIG_STATE_BLOCKED, 'reason': CONFIG_CANDIDATE_OVERSIZED, **source_config_digests}
        try:
            _validate_runtime_policy_bytes(candidate_config_bytes)
        except ValueError:
            return {'state': CONFIG_STATE_BLOCKED, 'reason': CONFIG_CANDIDATE_POLICY_INVALID, **source_config_digests}
        candidate_config_digest = _store_config_candidate(locked_config_home, candidate_config_bytes)
        candidate_preview_result = {
            'state': CONFIG_STATE_PREPARED, 'candidate_sha256': candidate_config_digest,
            'updated_paths': config_merge_result.updated_config_paths, 'applied': False, **source_config_digests,
        }
        if _selection_revision_locked is not None:
            candidate_preview_result['selection_revision'] = _selection_revision_locked(locked_config_home)
        return candidate_preview_result
