"""독립 Hermes의 운영 홈을 준비한다. 서버는 시작하지 않는다."""
from pathlib import Path
import json
import os
import shutil
import stat
import subprocess
from typing import NamedTuple

from workflow.domains.hermes_agent.runtime_home import (
    _validate_runtime_policy_bytes, apply_runtime_defaults, stage_runtime_skills,
)
from workflow.domains.hermes_agent.runtime_integrity import HERMES_RUNTIME_REVISION, verify_hermes_runtime_integrity


WORKSPACE_LOCAL_DIRECTORY = '.local'
LEGACY_RUNTIME_DIRECTORY = 'hermes-agent-runtime'
INDEPENDENT_ROOT_DIRECTORY = 'hermes-independent'
RUNTIME_RELEASE_DIRECTORY = 'releases'
INDEPENDENT_HOME_DIRECTORY = 'home'
INDEPENDENT_ENVIRONMENT_DIRECTORY = 'venv'
RUNTIME_ENVIRONMENT_DIRECTORY = '.venv'
ENVIRONMENT_PYTHON_PATH = 'bin/python'
ENVIRONMENT_CONFIG_NAME = 'pyvenv.cfg'
RUNTIME_METADATA_MATCHED = 'metadata_matched'
MANAGEMENT_ENVIRONMENT_VARIABLE = 'VIRTUAL_ENVIRONMENT_PATH'
ACTIVE_ENVIRONMENT_VARIABLE = 'VIRTUAL_ENV'
UV_VARIABLE_PREFIX = 'UV_'
UV_PROJECT_ENVIRONMENT_KEY = 'UV_PROJECT_ENVIRONMENT'
MANAGED_UV_PATH = 'bin/uv'
UV_EXECUTABLE_NAME = 'uv'
UV_EXECUTABLE_MISSING = 'uv_missing'
LOCK_CHECK_FAILED = 'check_failed'
LOCK_CHECK_TIMEOUT_SECONDS = 30
LOCK_CHECK_COMMAND = ('sync', '--project')
LOCK_CHECK_OPTIONS = ('--locked', '--no-dev', '--extra', 'mcp', '--check', '--offline', '--no-cache')
RUNTIME_STATE_UNAVAILABLE = 'unavailable'
RUNTIME_STATE_VERIFIED = 'verified'
RUNTIME_STATE_UNVERIFIED = 'unverified'
RUNTIME_STATE_UNCONFIRMED = 'unconfirmed'
RUNTIME_STATE_BLOCKED = 'blocked'
RUNTIME_STATE_PREPARED = 'prepared'
RUNTIME_STATUS_CONFLICT = 'conflict'
RUNTIME_INTEGRATION_DISCONNECTED = 'not_connected'
RUNTIME_PROCESS_UNOBSERVED = 'unobserved'
RUNTIME_INTEGRITY_UNCONFIRMED = 'integrity_unconfirmed'
RUNTIME_RELEASE_INVALID = 'release_path_invalid'
RUNTIME_ENVIRONMENT_INVALID = 'environment_missing_or_invalid'
EFFECTIVE_POLICY_UNVERIFIED = 'managed_overlay_and_launch_environment'
TOOL_ISOLATION_UNVERIFIED = 'host_file_access_in_tool_process'
CONFIG_PREVIEW_UNAVAILABLE = 'preview_unavailable'
CONFIG_SELECTION_UNCONFIRMED = 'config_selection_unconfirmed'
RUNTIME_CONFIG_CONFLICT = 'config_conflict'
RUNTIME_SKILL_CONFLICT = 'skill_conflict'
PREPARATION_STATE_KEY = 'state'
PREPARATION_STATUS_KEY = 'status'
PREPARATION_REASON_KEY = 'reason'


BOUNDARY_STATE_OBSERVED = 'observed'
GATEWAY_INTEGRATION_KEY = 'integration'
GATEWAY_ISOLATION_KEY = 'isolation'
DIRECT_WORKSPACE_KEY = 'direct_workspace'
RUNTIME_STATE_AVAILABLE = 'available'
DEPENDENCY_PROBE_TIMEOUT_SECONDS = 10
BUBBLEWRAP_EXECUTABLE_NAME = 'bwrap'
BUBBLEWRAP_EXECUTABLE_MISSING = 'bubblewrap_missing'
BUBBLEWRAP_PROBE_FAILED = 'probe_failed'
BUBBLEWRAP_NAMESPACE_UNAVAILABLE = 'namespace_unavailable'
BUBBLEWRAP_PROBE_ARGUMENTS = (
    '--unshare-all', '--clearenv',
    '--ro-bind', '/usr', '/usr',
    '--ro-bind', '/bin', '/bin',
    '--ro-bind', '/lib', '/lib',
    '--ro-bind', '/lib64', '/lib64',
    '--proc', '/proc', '--dev', '/dev', '--', '/bin/true',
)
MCP_PYTHON_MISSING = 'python_missing'
MCP_INSPECTION_FAILED = 'inspection_failed'
MCP_VERSION_MISMATCH = 'version_mismatch'
MCP_VERSIONS_KEY = 'versions'
MCP_REQUIRED_VERSIONS = {'mcp': '2.3.0', 'httpx2': '2.15.1', 'starlette': '1.9.0'}
MCP_PYTHON_OPTIONS = ('-I', '-c')
MCP_VERSION_SCRIPT = '''
import importlib.metadata
import json
import sys

installed_package_versions = {}
for requested_package_name in sys.argv[1:]:
    try:
        installed_package_versions[requested_package_name] = importlib.metadata.version(requested_package_name)
    except importlib.metadata.PackageNotFoundError:
        installed_package_versions[requested_package_name] = None
print(json.dumps(installed_package_versions))
'''


class IndependentRuntimePaths(NamedTuple):
    process_registry_root: Path
    python_environment_path: Path


def _unavailable_runtime_check(check_failure_reason: str) -> dict:
    return {PREPARATION_STATE_KEY: RUNTIME_STATE_UNAVAILABLE, PREPARATION_REASON_KEY: check_failure_reason}


def _unverified_effective_policy() -> dict:
    return {'state': RUNTIME_STATE_UNVERIFIED, 'reason': EFFECTIVE_POLICY_UNVERIFIED}


def inspect_bubblewrap() -> dict:
    """현재 실행 위치에서 필요한 네임스페이스 생성 가능성을 관측한다.

    이 검사는 서버의 마운트·네트워크·하위 작업 격리를 보증하지 않는다.
    실패 시 비격리 실행으로 대체해서는 안 된다.
    """
    bubblewrap_executable_path = shutil.which(BUBBLEWRAP_EXECUTABLE_NAME)
    if bubblewrap_executable_path is None:
        return _unavailable_runtime_check(BUBBLEWRAP_EXECUTABLE_MISSING)
    try:
        namespace_probe_result = subprocess.run(
            [bubblewrap_executable_path, *BUBBLEWRAP_PROBE_ARGUMENTS],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=DEPENDENCY_PROBE_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return _unavailable_runtime_check(BUBBLEWRAP_PROBE_FAILED)
    if namespace_probe_result.returncode != 0:
        return _unavailable_runtime_check(BUBBLEWRAP_NAMESPACE_UNAVAILABLE)
    return {PREPARATION_STATE_KEY: RUNTIME_STATE_AVAILABLE}


def _read_mcp_versions(python_executable_path: Path) -> dict | None:
    """조회 실패는 None으로, 설치되지 않은 패키지는 해당 버전 값만 None으로 표시한다."""
    try:
        version_probe_result = subprocess.run(
            [str(python_executable_path), *MCP_PYTHON_OPTIONS, MCP_VERSION_SCRIPT, *MCP_REQUIRED_VERSIONS],
            capture_output=True,
            text=True,
            timeout=DEPENDENCY_PROBE_TIMEOUT_SECONDS,
        )
        if version_probe_result.returncode != 0:
            return None
        installed_package_versions = json.loads(version_probe_result.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    if not isinstance(installed_package_versions, dict):
        return None
    if installed_package_versions.keys() != MCP_REQUIRED_VERSIONS.keys():
        return None
    return installed_package_versions


def inspect_mcp_python(python: str | Path) -> dict:
    """지정된 Python에서 고정 MCP 의존성을 확인하고 불일치 시 실제 버전을 함께 반환한다."""
    python_executable_path = Path(python)
    if not python_executable_path.is_file():
        return _unavailable_runtime_check(MCP_PYTHON_MISSING)
    installed_package_versions = _read_mcp_versions(python_executable_path)
    if installed_package_versions is None:
        return _unavailable_runtime_check(MCP_INSPECTION_FAILED)
    if installed_package_versions != MCP_REQUIRED_VERSIONS:
        return {**_unavailable_runtime_check(MCP_VERSION_MISMATCH), MCP_VERSIONS_KEY: installed_package_versions}
    return {PREPARATION_STATE_KEY: RUNTIME_STATE_AVAILABLE, MCP_VERSIONS_KEY: installed_package_versions}


def inspect_mcp_dependencies(runtime):
    return inspect_mcp_python(Path(runtime) / RUNTIME_ENVIRONMENT_DIRECTORY / ENVIRONMENT_PYTHON_PATH)


def _require_private_directory(runtime_directory_path: Path, validation_error_message: str):
    directory_stat_result = runtime_directory_path.lstat()
    if (
        not stat.S_ISDIR(directory_stat_result.st_mode)
        or directory_stat_result.st_uid != os.geteuid()
        or stat.S_IMODE(directory_stat_result.st_mode) & 0o077
    ):
        raise ValueError(validation_error_message)


def _resolve_runtime_paths(runtime_source_path: Path) -> IndependentRuntimePaths:
    """고정 릴리스는 자체 가상환경을 사용하지만 등록부는 릴리스 바깥의 독립 운영 루트에 둔다."""
    release_parent_path = runtime_source_path.parent
    independent_root_path = release_parent_path.parent
    if (
        runtime_source_path.name == HERMES_RUNTIME_REVISION
        and release_parent_path.name == RUNTIME_RELEASE_DIRECTORY
        and independent_root_path.name == INDEPENDENT_ROOT_DIRECTORY
    ):
        for private_directory_path in (independent_root_path, release_parent_path):
            _require_private_directory(private_directory_path, 'Hermes 릴리스 경로는 소유자 전용이어야 합니다.')
        return IndependentRuntimePaths(independent_root_path, runtime_source_path / RUNTIME_ENVIRONMENT_DIRECTORY)

    independent_root_path = runtime_source_path.parent / INDEPENDENT_ROOT_DIRECTORY
    return IndependentRuntimePaths(independent_root_path, independent_root_path / INDEPENDENT_ENVIRONMENT_DIRECTORY)


def independent_environment_for_runtime(runtime):
    """기존 소스와 고정 릴리스 각각의 Python 환경 경로를 반환한다."""
    return _resolve_runtime_paths(Path(runtime)).python_environment_path


def _find_uv_executable() -> str | None:
    from workflow.common.management_environment import resolve_management_environment

    management_environment_path = resolve_management_environment(MANAGEMENT_ENVIRONMENT_VARIABLE, RUNTIME_ENVIRONMENT_DIRECTORY)
    managed_uv_executable = management_environment_path / MANAGED_UV_PATH
    if managed_uv_executable.is_file() and os.access(managed_uv_executable, os.X_OK):
        return str(managed_uv_executable)
    return shutil.which(UV_EXECUTABLE_NAME)


def _lock_check_environment(python_environment_path: Path) -> dict[str, str]:
    """호출자의 활성 환경과 uv 설정을 제외하고 검사할 가상환경만 지정한다."""
    lock_check_environment = {
        environment_variable_name: environment_variable_value for environment_variable_name, environment_variable_value in os.environ.items()
        if environment_variable_name != ACTIVE_ENVIRONMENT_VARIABLE
        and not environment_variable_name.startswith(UV_VARIABLE_PREFIX)
    }
    lock_check_environment[UV_PROJECT_ENVIRONMENT_KEY] = str(python_environment_path)
    return lock_check_environment


def inspect_independent_lock(runtime):
    """설치나 동기화 없이 오프라인으로 가상환경의 메타데이터와 잠금 파일을 대조한다."""
    runtime_source_path = Path(runtime)
    try:
        python_environment_path = independent_environment_for_runtime(runtime_source_path)
    except (OSError, ValueError):
        return _unavailable_runtime_check(RUNTIME_RELEASE_INVALID)
    if (
        python_environment_path.is_symlink()
        or not (python_environment_path / ENVIRONMENT_CONFIG_NAME).is_file()
        or not (python_environment_path / ENVIRONMENT_PYTHON_PATH).is_file()
    ):
        return _unavailable_runtime_check(RUNTIME_ENVIRONMENT_INVALID)

    uv_executable_path = _find_uv_executable()
    if not uv_executable_path:
        return _unavailable_runtime_check(UV_EXECUTABLE_MISSING)
    try:
        lock_check_result = subprocess.run(
            [uv_executable_path, *LOCK_CHECK_COMMAND, str(runtime_source_path), *LOCK_CHECK_OPTIONS],
            env=_lock_check_environment(python_environment_path),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=LOCK_CHECK_TIMEOUT_SECONDS, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return _unavailable_runtime_check(LOCK_CHECK_FAILED)
    if lock_check_result.returncode != 0:
        return _unavailable_runtime_check(LOCK_CHECK_FAILED)
    return {'state': RUNTIME_METADATA_MATCHED}


def _inspect_runtime_integrity(runtime_source_path: Path) -> dict:
    try:
        verify_hermes_runtime_integrity(runtime_source_path)
    except (OSError, ValueError):
        return _unavailable_runtime_check(RUNTIME_INTEGRITY_UNCONFIRMED)
    return {'state': RUNTIME_STATE_VERIFIED}


def inspect_independent_runtime(runtime):
    """경로를 생성하거나 서버를 시작하지 않고 각 점검 결과를 독립적으로 반환한다."""
    from workflow.domains.hermes_agent.independent_process_registry import observe_private_process_registry

    runtime_source_path = Path(runtime)
    runtime_integrity_result = _inspect_runtime_integrity(runtime_source_path)
    try:
        independent_runtime_paths = _resolve_runtime_paths(runtime_source_path)
        independent_lock_result = inspect_independent_lock(runtime_source_path)
    except (OSError, ValueError):
        independent_runtime_paths = None
        independent_lock_result = _unavailable_runtime_check(RUNTIME_RELEASE_INVALID)

    process_registry_result = (
        observe_private_process_registry(independent_runtime_paths.process_registry_root)
        if independent_runtime_paths is not None else {'state': RUNTIME_STATE_UNCONFIRMED}
    )
    runtime_dependency_result = inspect_mcp_dependencies(runtime_source_path)
    if independent_runtime_paths is None:
        independent_dependency_result = _unavailable_runtime_check(RUNTIME_RELEASE_INVALID)
    else:
        independent_python_path = independent_runtime_paths.python_environment_path / ENVIRONMENT_PYTHON_PATH
        independent_dependency_result = inspect_mcp_python(independent_python_path)
    return {
        GATEWAY_INTEGRATION_KEY: RUNTIME_INTEGRATION_DISCONNECTED,
        'process_state': RUNTIME_PROCESS_UNOBSERVED,
        'process_record': process_registry_result,
        'runtime_integrity': runtime_integrity_result,
        'mcp_dependencies': runtime_dependency_result,
        'independent_mcp_dependencies': independent_dependency_result,
        'independent_lock': independent_lock_result,
        'effective_policy': _unverified_effective_policy(),
        'tool_isolation': {'state': RUNTIME_STATE_UNVERIFIED, 'reason': TOOL_ISOLATION_UNVERIFIED},
        'sandbox_probe': inspect_bubblewrap(),
    }


def _preview_config_conflict(runtime_home_path, default_config_result):
    from workflow.domains.hermes_agent.independent_config_selection import preview_config_candidate

    try:
        config_candidate_preview = preview_config_candidate(runtime_home_path)
    except (OSError, ValueError):
        config_candidate_preview = {'state': RUNTIME_STATE_BLOCKED, 'reason': CONFIG_PREVIEW_UNAVAILABLE}
    return {
        'state': RUNTIME_STATE_BLOCKED, 'reason': RUNTIME_CONFIG_CONFLICT,
        'config': default_config_result, 'reconciliation': config_candidate_preview,
    }


def prepare_independent_runtime(runtime, home, workspace):
    """검증된 선택본이 있으면 운영 원본을 보존하고 선택본의 정책을 확인한다.

    준비 완료는 설정과 스킬에 한정된다. 의존성·격리 관측 결과는 별도로 반환한다.
    """
    from workflow.domains.hermes_agent.independent_config_selection import CONFIG_STATE_SELECTED, read_config_for_launch

    verify_hermes_runtime_integrity(Path(runtime))
    prepared_config_result = apply_runtime_defaults(home)
    try:
        launch_config_bytes, config_selection_details = read_config_for_launch(home)
    except (OSError, ValueError):
        launch_config_bytes = None
        config_selection_details = {'state': RUNTIME_STATE_UNCONFIRMED}

    selection_record_state = config_selection_details[PREPARATION_STATE_KEY]
    if selection_record_state == CONFIG_STATE_SELECTED:
        prepared_config_result = {'status': CONFIG_STATE_SELECTED, **config_selection_details}
    elif prepared_config_result[PREPARATION_STATUS_KEY] == RUNTIME_STATUS_CONFLICT:
        return _preview_config_conflict(home, prepared_config_result)
    elif selection_record_state == RUNTIME_STATE_UNCONFIRMED:
        return {
            'state': RUNTIME_STATE_BLOCKED, 'reason': CONFIG_SELECTION_UNCONFIRMED, 'config': prepared_config_result,
        }

    runtime_policy_result = _validate_runtime_policy_bytes(launch_config_bytes)
    staged_runtime_skills = stage_runtime_skills(home, workspace)
    skill_conflict_reasons = {
        runtime_skill_name: skill_stage_result[PREPARATION_REASON_KEY]
        for runtime_skill_name, skill_stage_result in staged_runtime_skills.items()
        if skill_stage_result[PREPARATION_STATUS_KEY] == RUNTIME_STATUS_CONFLICT
    }
    if skill_conflict_reasons:
        return {'state': RUNTIME_STATE_BLOCKED, 'reason': RUNTIME_SKILL_CONFLICT, 'conflicts': skill_conflict_reasons}
    return {
        'state': RUNTIME_STATE_PREPARED,
        'config': prepared_config_result,
        'policy': runtime_policy_result,
        'effective_policy': _unverified_effective_policy(),
        'skill_count': len(staged_runtime_skills),
        'mcp_dependencies': inspect_mcp_dependencies(runtime),
        'sandbox_probe': inspect_bubblewrap(),
    }


def private_independent_root(workspace):
    """신뢰된 작업공간 아래 소유자 전용 독립 운영 경로를 확보한다."""
    local_workspace_path = Path(workspace) / WORKSPACE_LOCAL_DIRECTORY
    local_directory_stat = local_workspace_path.lstat()
    if not stat.S_ISDIR(local_directory_stat.st_mode) or local_directory_stat.st_uid != os.geteuid():
        raise ValueError('Hermes 운영 경로의 부모를 확인할 수 없습니다.')
    independent_root_path = local_workspace_path / INDEPENDENT_ROOT_DIRECTORY
    independent_root_path.mkdir(mode=0o700, exist_ok=True)
    _require_private_directory(independent_root_path, 'Hermes 운영 디렉터리는 소유자 전용이어야 합니다.')
    return independent_root_path


def gateway_runtime_source(runtime_workspace_path: Path) -> Path:
    """게이트웨이는 고정 릴리스 전환 전까지 기존 소스 경로를 사용한다."""
    return runtime_workspace_path / WORKSPACE_LOCAL_DIRECTORY / LEGACY_RUNTIME_DIRECTORY


def inspect_gateway_boundary(runtime_workspace_path: Path) -> dict:
    """두 검사의 개별 결과를 보존한다. 모두 관측돼도 서버 연결 여부는 확인하지 않는다."""
    from workflow.domains.hermes_agent.independent_boundary_probe import (
        inspect_direct_workspace_masks, inspect_isolated_workspace,
    )

    runtime_source_path = gateway_runtime_source(runtime_workspace_path)
    python_environment_path = independent_environment_for_runtime(runtime_source_path)
    isolated_workspace_result = inspect_isolated_workspace(runtime_source_path, python_environment_path)
    direct_workspace_result = inspect_direct_workspace_masks(runtime_source_path, python_environment_path)
    isolated_workspace_state = isolated_workspace_result[PREPARATION_STATE_KEY]
    direct_workspace_state = direct_workspace_result[PREPARATION_STATE_KEY]
    both_checks_observed = isolated_workspace_state == direct_workspace_state == BOUNDARY_STATE_OBSERVED
    return {
        PREPARATION_STATE_KEY: BOUNDARY_STATE_OBSERVED if both_checks_observed else RUNTIME_STATE_UNCONFIRMED,
        GATEWAY_ISOLATION_KEY: isolated_workspace_result,
        DIRECT_WORKSPACE_KEY: direct_workspace_result,
        GATEWAY_INTEGRATION_KEY: RUNTIME_INTEGRATION_DISCONNECTED,
    }


def prepare_gateway_runtime(workspace):
    """운영 루트 생성 전 소스를 확인하고 설정과 스킬 준비가 끝난 경우에만 서버 비밀을 준비한다."""
    from workflow.domains.hermes_agent.independent_secrets import prepare_server_secret

    runtime_workspace_path = Path(workspace)
    runtime_source_path = gateway_runtime_source(runtime_workspace_path)
    verify_hermes_runtime_integrity(runtime_source_path)
    independent_root_path = private_independent_root(runtime_workspace_path)
    runtime_home_path = independent_root_path / INDEPENDENT_HOME_DIRECTORY
    runtime_preparation_result = prepare_independent_runtime(runtime_source_path, runtime_home_path, runtime_workspace_path)
    gateway_preparation_result = {
        **runtime_preparation_result,
        GATEWAY_INTEGRATION_KEY: RUNTIME_INTEGRATION_DISCONNECTED,
        'process_state': RUNTIME_PROCESS_UNOBSERVED,
    }
    if runtime_preparation_result[PREPARATION_STATE_KEY] != RUNTIME_STATE_PREPARED:
        return gateway_preparation_result
    server_secret_result = prepare_server_secret(independent_root_path)
    independent_python_path = independent_root_path / INDEPENDENT_ENVIRONMENT_DIRECTORY / ENVIRONMENT_PYTHON_PATH
    return {
        **gateway_preparation_result,
        'independent_mcp_dependencies': inspect_mcp_python(independent_python_path),
        'server_secret': server_secret_result,
    }
