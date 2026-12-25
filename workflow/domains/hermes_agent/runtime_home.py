"""독립 Hermes 운영 홈의 Git 관리 초기 설정을 충돌 없이 적용한다.

이 모듈은 서버를 기동하거나 기존 작업별 실행 경로에 연결하지 않는다.
"""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile


CONFIG_LOCK_FILENAME = '.slime-defaults.lock'
CONFIG_BASELINE_DIRECTORY = '.slime-baselines'
CONFIG_BASELINE_SUFFIX = '.bin'
DEFAULT_TEMPORARY_PREFIX = '.slime-default-'
DEFAULTS = Path(__file__).with_name('runtime_defaults')
MAX_BYTES = 1024 * 1024
MANAGED_FILE = 'config.yaml'
STATE_FILE = '.slime-defaults.json'


def _read_regular(path):
    """심볼릭 링크와 대용량 파일을 따르지 않고 읽는다."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except FileNotFoundError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_BYTES:
            raise ValueError(f'일반 파일이 아니거나 크기 제한 초과: {path}')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError(f'크기 제한 초과: {path}')
        return data
    finally:
        os.close(fd)


def _digest(data):
    return hashlib.sha256(data).hexdigest()


@contextmanager
def _staged_config_file(target_directory_path, config_file_bytes, temporary_file_prefix, temporary_file_suffix=''):
    """동기화한 임시 파일만 넘긴다. 권한 설정이나 스트림 생성이 실패해도 원래 fd와 경로를 정리한다."""
    temporary_file_descriptor, temporary_file_path = tempfile.mkstemp(
        prefix=temporary_file_prefix, suffix=temporary_file_suffix, dir=target_directory_path
    )
    try:
        try:
            os.fchmod(temporary_file_descriptor, 0o600)
            with os.fdopen(temporary_file_descriptor, 'wb', closefd=False) as temporary_file_stream:
                temporary_file_stream.write(config_file_bytes)
                temporary_file_stream.flush()
                os.fsync(temporary_file_descriptor)
        finally:
            os.close(temporary_file_descriptor)
        yield temporary_file_path
    finally:
        try:
            os.unlink(temporary_file_path)
        except FileNotFoundError:
            pass


def _write_new(target_file_path, config_file_bytes):
    """완성된 임시 파일을 새 경로에만 연결하며 기존 파일을 교체하지 않는다."""
    with _staged_config_file(target_file_path.parent, config_file_bytes, DEFAULT_TEMPORARY_PREFIX) as temporary_file_path:
        os.link(temporary_file_path, target_file_path, follow_symlinks=False)
        parent_directory_descriptor = os.open(target_file_path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(parent_directory_descriptor)
        finally:
            os.close(parent_directory_descriptor)


def _ensure_baseline(home, data):
    """Git 배포본만 내용 해시로 보존한다. 운영자 수정본은 저장하지 않는다."""
    directory = Path(home) / CONFIG_BASELINE_DIRECTORY
    directory.mkdir(mode=0o700, exist_ok=True)
    info = directory.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077):
        raise ValueError('Hermes 초기 설정 기준본 디렉터리 오류')
    path = directory / (_digest(data) + CONFIG_BASELINE_SUFFIX)
    try:
        _write_new(path, data)
    except FileExistsError:
        if _read_regular(path) != data:
            raise ValueError('Hermes 초기 설정 기준본이 다릅니다.') from None
    return path


def _apply_managed_file(home, filename, template):
    home = Path(home)
    if home.is_symlink():
        raise ValueError('Hermes 운영 홈은 심볼릭 링크일 수 없습니다.')
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not home.is_dir() or home.is_symlink():
        raise ValueError('Hermes 운영 홈이 디렉터리가 아닙니다.')
    lock_fd = os.open(home / CONFIG_LOCK_FILENAME, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(lock_fd).st_mode):
            raise ValueError('Hermes 설정 잠금이 일반 파일이 아닙니다.')
        fcntl.flock(lock_fd, fcntl.LOCK_EX)
        current = _read_regular(home / filename)
        raw_state = _read_regular(home / STATE_FILE)
        try:
            state = json.loads(raw_state) if raw_state is not None else None
        except (ValueError, UnicodeError) as error:
            raise ValueError('Hermes 초기 설정 적용 기록이 손상되었습니다.') from error
        if state is not None and (not isinstance(state, dict) or set(state) != {'version', 'sha256'} or type(state['version']) is not int or state['version'] != 1 or not isinstance(state['sha256'], str) or len(state['sha256']) != 64 or any(c not in '0123456789abcdef' for c in state['sha256'])):
            raise ValueError('Hermes 초기 설정 적용 기록 형식이 잘못되었습니다.')
        desired_hash = _digest(template)
        if current is None and state is not None:
            return {'status': 'conflict', 'reason': 'managed_file_missing'}
        if current is not None and state is None:
            return {'status': 'conflict', 'reason': 'unmanaged_file'}
        if current is not None and _digest(current) != state['sha256']:
            return {'status': 'conflict', 'reason': 'modified_file'}
        if current is not None and _digest(current) == desired_hash:
            _ensure_baseline(home, template)
            return {'status': 'unchanged', 'sha256': desired_hash}
        if current is not None:
            # 외부 편집기는 이 잠금을 사용하지 않을 수 있다. 기존 파일을
            # 확인한 뒤 교체하면 그 사이의 수정이 사라질 수 있으므로 보류한다.
            return {'status': 'conflict', 'reason': 'update_requires_reconciliation',
                    'current_sha256': _digest(current), 'desired_sha256': desired_hash}
        # Git 원본을 먼저 보존한다. 파일과 기록 사이의 장애는 충돌로 남긴다.
        _ensure_baseline(home, template)
        try:
            _write_new(home / filename, template)
        except FileExistsError:
            return {'status': 'conflict', 'reason': 'concurrent_file_creation'}
        _write_new(home / STATE_FILE, (json.dumps({'version': 1, 'sha256': desired_hash}, sort_keys=True) + '\n').encode())
        return {'status': 'applied', 'sha256': desired_hash}
    finally:
        os.close(lock_fd)


def apply_runtime_defaults(home, defaults=DEFAULTS):
    """초기 설정을 적용한다. 부모 경로는 호출자가 신뢰할 수 있어야 한다.

    미관리 파일, 사용자 수정 및 중단된 쓰기는 덮어쓰지 않는다.
    """
    template = _read_regular(Path(defaults) / MANAGED_FILE)
    if template is None:
        raise ValueError('Hermes 초기 설정이 없습니다.')
    return _apply_managed_file(home, MANAGED_FILE, template)


def _validate_runtime_policy_bytes(raw):
    """읽어 들인 정확한 바이트의 원본 설정 정책을 검증한다."""
    import yaml

    class UniqueSafeLoader(yaml.SafeLoader):
        pass

    def construct_mapping(loader, node, deep=False):
        result = {}
        for key_node, value_node in node.value:
            key = loader.construct_object(key_node, deep=deep)
            if not isinstance(key, str) or key in result:
                raise ValueError('Hermes 설정에 중복되거나 잘못된 키가 있습니다.')
            result[key] = loader.construct_object(value_node, deep=deep)
        return result

    UniqueSafeLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, construct_mapping)
    if raw is None:
        raise ValueError('Hermes 운영 설정이 없습니다.')
    try:
        config = yaml.load(raw, Loader=UniqueSafeLoader)
    except (yaml.YAMLError, UnicodeError) as error:
        raise ValueError('Hermes 운영 설정을 읽을 수 없습니다.') from error
    desktop = config.get('desktop') if isinstance(config, dict) else None
    auto = desktop.get('auto_continue') if isinstance(desktop, dict) else None
    if not isinstance(auto, dict) or auto.get('enabled') is not False:
        raise ValueError('Hermes 중단 작업 자동 재실행을 명시적으로 꺼야 합니다.')
    return {'auto_continue': False}


def validate_runtime_policy(home):
    """운영 설정의 원본 값만 확인한다. 유효 설정의 관리 덮어쓰기는 별도다."""
    return _validate_runtime_policy_bytes(_read_regular(Path(home) / MANAGED_FILE))


def stage_runtime_skills(home, workspace):
    """등록된 스킬을 별도 디렉터리에 준비한다. 활성화는 수행하지 않는다.

    로컬 스킬이 같은 이름을 갖거나 기존 관리본이 수정됐다면 그 스킬은
    덮어쓰지 않는다. 삭제된 등록 항목과 사용자 파일도 삭제하지 않는다.
    """
    from workflow.domains.hermes_agent.workflow_skills import SKILL_ROOT, load_skill_registry

    home = Path(home)
    workspace = Path(workspace)
    if home.is_symlink():
        raise ValueError('Hermes 운영 홈은 심볼릭 링크일 수 없습니다.')
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    staged = home / 'slime-managed-skills'
    local = home / 'skills'
    if staged.is_symlink() or local.is_symlink():
        raise ValueError('스킬 루트는 심볼릭 링크일 수 없습니다.')
    if local.exists() and not local.is_dir():
        raise ValueError('로컬 스킬 루트가 디렉터리가 아닙니다.')
    staged.mkdir(mode=0o700, exist_ok=True)
    results = {}
    for name, _terms in load_skill_registry(workspace):
        local_skill = local / name
        if local_skill.exists() or local_skill.is_symlink():
            results[name] = {'status': 'conflict', 'reason': 'local_skill_collision'}
            continue
        template = _read_regular(workspace / SKILL_ROOT / name / 'SKILL.md')
        if template is None:
            raise ValueError('등록된 스킬 파일이 없습니다: ' + name)
        results[name] = _apply_managed_file(staged / name, 'SKILL.md', template)
    return results
