"""독립 Hermes의 운영 홈을 준비한다. 서버는 시작하지 않는다."""
from pathlib import Path
import json
import os
import shutil
import stat
import subprocess

from workflow.domains.hermes_agent.runtime_home import (
    apply_runtime_defaults, stage_runtime_skills,
)
from workflow.domains.hermes_agent.runtime_integrity import verify_hermes_runtime_integrity


def inspect_bubblewrap():
    """현재 실행 위치에서 필요한 네임스페이스 생성 가능성을 관측한다.

    이 검사는 서버의 마운트·네트워크·하위 작업 격리를 보증하지 않는다.
    실패 시 비격리 실행으로 대체해서는 안 된다.
    """
    executable = shutil.which('bwrap')
    if executable is None:
        return {'state': 'unavailable', 'reason': 'bubblewrap_missing'}
    command = [executable, '--unshare-all', '--clearenv', '--ro-bind', '/usr', '/usr',
               '--ro-bind', '/bin', '/bin', '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
               '--proc', '/proc', '--dev', '/dev', '--', '/bin/true']
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return {'state': 'unavailable', 'reason': 'probe_failed'}
    if result.returncode != 0:
        return {'state': 'unavailable', 'reason': 'namespace_unavailable'}
    return {'state': 'available'}


def inspect_mcp_python(python):
    """지정된 Python에서 고정 MCP 선택 의존성을 읽기만 한다."""
    python = Path(python)
    if not python.is_file():
        return {'state': 'unavailable', 'reason': 'python_missing'}
    code = '''import importlib.metadata as m, json
names = ("mcp", "httpx2", "starlette")
versions = {}
for name in names:
    try:
        versions[name] = m.version(name)
    except m.PackageNotFoundError:
        versions[name] = None
print(json.dumps(versions))
'''
    expected = {'mcp': '2.3.0', 'httpx2': '2.15.1', 'starlette': '1.9.0'}
    try:
        result = subprocess.run([str(python), '-I', '-c', code], capture_output=True, text=True, timeout=10)
        versions = json.loads(result.stdout) if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        versions = None
    if not isinstance(versions, dict) or set(versions) != set(expected):
        return {'state': 'unavailable', 'reason': 'inspection_failed'}
    if versions != expected:
        return {'state': 'unavailable', 'reason': 'version_mismatch', 'versions': versions}
    return {'state': 'available', 'versions': versions}


def inspect_mcp_dependencies(runtime):
    return inspect_mcp_python(Path(runtime) / '.venv/bin/python')


def independent_environment_for_runtime(runtime):
    """기존 소스와 고정 릴리스 각각의 Python 경로를 구분한다."""
    from workflow.domains.hermes_agent.runtime_integrity import HERMES_RUNTIME_REVISION
    runtime = Path(runtime)
    if (runtime.name == HERMES_RUNTIME_REVISION and runtime.parent.name == 'releases'
            and runtime.parent.parent.name == 'hermes-independent'):
        for directory in (runtime.parent.parent, runtime.parent):
            info = directory.lstat()
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                    or stat.S_IMODE(info.st_mode) & 0o077):
                raise ValueError('Hermes 릴리스 경로는 소유자 전용이어야 합니다.')
        return runtime / '.venv'
    return runtime.parent / 'hermes-independent/venv'


def inspect_independent_lock(runtime):
    """오프라인으로 별도 venv의 설치 메타데이터와 잠금 동기화를 확인한다."""
    from workflow.common.management_environment import resolve_management_environment
    runtime = Path(runtime)
    try:
        environment = independent_environment_for_runtime(runtime)
    except (OSError, ValueError):
        return {'state': 'unavailable', 'reason': 'release_path_invalid'}
    if environment.is_symlink() or not (environment / 'pyvenv.cfg').is_file() or not (environment / 'bin/python').is_file():
        return {'state': 'unavailable', 'reason': 'environment_missing_or_invalid'}
    managed_uv = resolve_management_environment('VIRTUAL_ENVIRONMENT_PATH', '.venv') / 'bin/uv'
    uv = str(managed_uv) if managed_uv.is_file() and os.access(managed_uv, os.X_OK) else shutil.which('uv')
    if not uv:
        return {'state': 'unavailable', 'reason': 'uv_missing'}
    env = {key: value for key, value in os.environ.items() if key != 'VIRTUAL_ENV' and not key.startswith('UV_')}
    env['UV_PROJECT_ENVIRONMENT'] = str(environment)
    command = [uv, 'sync', '--project', str(runtime), '--locked', '--no-dev', '--extra', 'mcp',
               '--check', '--offline', '--no-cache']
    try:
        result = subprocess.run(command, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return {'state': 'unavailable', 'reason': 'check_failed'}
    return {'state': 'metadata_matched'} if result.returncode == 0 else {'state': 'unavailable', 'reason': 'check_failed'}


def inspect_independent_runtime(runtime):
    """설정이나 프로세스를 변경하지 않고 전환에 필요한 관측 결과를 반환한다."""
    from workflow.domains.hermes_agent.independent_process_registry import observe_private_process_registry
    try:
        verify_hermes_runtime_integrity(Path(runtime))
        integrity = {'state': 'verified'}
    except (OSError, ValueError):
        integrity = {'state': 'unavailable', 'reason': 'integrity_unconfirmed'}
    try:
        independent_python = independent_environment_for_runtime(runtime) / 'bin/python'
        root = (Path(runtime).parent.parent if independent_python == Path(runtime) / '.venv'
                else Path(runtime).parent / 'hermes-independent')
        independent_lock = inspect_independent_lock(runtime)
    except (OSError, ValueError):
        independent_python = None
        root = None
        independent_lock = {'state': 'unavailable', 'reason': 'release_path_invalid'}
    return {'integration': 'not_connected', 'process_state': 'unobserved',
            'process_record': observe_private_process_registry(root) if root is not None else {'state': 'unconfirmed'},
            'runtime_integrity': integrity, 'mcp_dependencies': inspect_mcp_dependencies(runtime),
            'independent_mcp_dependencies': inspect_mcp_python(independent_python) if independent_python is not None else {'state': 'unavailable', 'reason': 'release_path_invalid'},
            'independent_lock': independent_lock,
            'effective_policy': {'state': 'unverified', 'reason': 'managed_overlay_and_launch_environment'},
            'tool_isolation': {'state': 'unverified', 'reason': 'host_file_access_in_tool_process'},
            'sandbox_probe': inspect_bubblewrap()}


def prepare_independent_runtime(runtime, home, workspace):
    """고정 소스 검증 후 초기 설정과 스킬을 준비한다.

    설정·스킬 충돌은 덮어쓰지 않고 blocked로 반환한다. 이 함수의 ready는
    준비 파일만 의미하며 서버·격리·GPU·MCP가 준비됐다는 뜻이 아니다.
    경로의 부모는 호출자가 신뢰할 수 있는 위치여야 한다.
    """
    verify_hermes_runtime_integrity(Path(runtime))
    settings = apply_runtime_defaults(home)
    from workflow.domains.hermes_agent.independent_config_selection import read_config_for_launch
    try:
        config_bytes, selection = read_config_for_launch(home)
    except (OSError, ValueError):
        config_bytes, selection = None, {'state': 'unconfirmed'}
    if settings['status'] == 'conflict':
        if selection['state'] != 'selected':
            from workflow.domains.hermes_agent.independent_config_selection import preview_config_candidate
            try:
                preview = preview_config_candidate(home)
            except (OSError, ValueError):
                preview = {'state': 'blocked', 'reason': 'preview_unavailable'}
            return {'state': 'blocked', 'reason': 'config_conflict', 'config': settings,
                    'reconciliation': preview}
        settings = {'status': 'selected', **selection}
    elif selection['state'] == 'unconfirmed':
        return {'state': 'blocked', 'reason': 'config_selection_unconfirmed', 'config': settings}
    elif selection['state'] == 'selected':
        settings = {'status': 'selected', **selection}
    from workflow.domains.hermes_agent.runtime_home import _validate_runtime_policy_bytes
    policy = _validate_runtime_policy_bytes(config_bytes)
    skills = stage_runtime_skills(home, workspace)
    conflicts = {name: item['reason'] for name, item in skills.items() if item['status'] == 'conflict'}
    if conflicts:
        return {'state': 'blocked', 'reason': 'skill_conflict', 'conflicts': conflicts}
    return {'state': 'prepared', 'config': settings, 'policy': policy,
            'effective_policy': {'state': 'unverified', 'reason': 'managed_overlay_and_launch_environment'},
            'skill_count': len(skills),
            'mcp_dependencies': inspect_mcp_dependencies(runtime), 'sandbox_probe': inspect_bubblewrap()}


def private_independent_root(workspace):
    """신뢰된 작업공간 아래 소유자 전용 독립 운영 경로를 확보한다."""
    workspace = Path(workspace)
    local = workspace / '.local'
    info = local.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid():
        raise ValueError('Hermes 운영 경로의 부모를 확인할 수 없습니다.')
    root = local / 'hermes-independent'
    root.mkdir(mode=0o700, exist_ok=True)
    info = root.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid() or stat.S_IMODE(info.st_mode) & 0o077:
        raise ValueError('Hermes 운영 디렉터리는 소유자 전용이어야 합니다.')
    return root


def prepare_gateway_runtime(workspace):
    """게이트웨이가 소유하는 고정 경로에 초기 파일을 준비한다."""
    workspace = Path(workspace)
    runtime = workspace / '.local/hermes-agent-runtime'
    verify_hermes_runtime_integrity(runtime)
    root = private_independent_root(workspace)
    result = prepare_independent_runtime(runtime, root / 'home', workspace)
    if result['state'] != 'prepared':
        return {**result, 'integration': 'not_connected', 'process_state': 'unobserved'}
    from workflow.domains.hermes_agent.independent_secrets import prepare_server_secret
    secret = prepare_server_secret(root)
    return {**result, 'independent_mcp_dependencies': inspect_mcp_python(root / 'venv/bin/python'),
            'server_secret': secret, 'integration': 'not_connected', 'process_state': 'unobserved'}
