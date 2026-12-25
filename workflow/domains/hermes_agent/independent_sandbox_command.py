"""고정 Hermes의 제한된 독립 실행 명령을 구성한다.

작업 공간과 모델은 아직 연결하지 않는다. 이 명령은 운영 전환 허가나
기존 작업별 격리와의 동등성을 제공하지 않는다.
"""
import fcntl
import os
from pathlib import Path
import shutil
import stat

from workflow.domains.hermes_agent.independent_sandbox_entry import (
    HERMES_CONFIG_NAME, HERMES_HOME_VARIABLE, PROVISION_SOCKET_PATH, SANDBOX_PYTHON_EXECUTABLE,
    READONLY_MCP_SCRIPT, SANDBOX_RUNTIME_PATH, validate_readonly_mcp_config,
)
from workflow.domains.hermes_agent.independent_sandbox_launch import (
    BUBBLEWRAP_EXECUTABLE_NAME, REQUIRED_ISOLATION_OPTIONS, SANDBOX_INFO_OPTION,
)
from workflow.domains.hermes_agent.readonly_mcp_bridge import READONLY_BRIDGE_SOCKET_NAME
from workflow.domains.hermes_agent.runtime_home import MAX_BYTES, _validate_runtime_policy_bytes
from workflow.domains.hermes_agent.runtime_integrity import verify_hermes_runtime_integrity

REQUIRED_CONFIG_SEALS = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
ENVIRONMENT_PYTHON_PATH = 'bin/python'
READ_ONLY_BIND = '--ro-bind'
WRITABLE_HOME_BIND = '--bind'
SEALED_CONFIG_BIND = '--ro-bind-data'
CREATE_CONTROL_DIRECTORY = ('--dir', '/control')
SYSTEM_LIBRARY_PATHS = ('/usr', '/bin', '/lib', '/lib64')
SANDBOX_HOME_PATH = '/hermes'
SANDBOX_ENTRY_PATH = '/control/entry.py'
SANDBOX_ENVIRONMENT_PATH = '/runtime/.venv'
SANDBOX_CONTROL_FILES = (
    ('independent_fd_handoff.py', '/control/handoff.py'),
    ('independent_unix_relay.py', '/control/relay.py'),
    ('independent_sandbox_entry.py', SANDBOX_ENTRY_PATH),
    ('independent_session_attach.py', '/control/session-attach.py'),
)
READONLY_SERVER_SOURCE = 'mcp/hermes_readonly_server.py'
READONLY_BRIDGE_TARGET = '/control/readonly'
SANDBOX_RUNTIME_OPTIONS = (
    '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev', '--chdir', SANDBOX_RUNTIME_PATH,
    '--setenv', 'HOME', '/tmp', '--setenv', HERMES_HOME_VARIABLE, SANDBOX_HOME_PATH,
    '--setenv', 'PATH', '/usr/bin:/bin',
)
SANDBOX_ENTRY_COMMAND = ('--', SANDBOX_PYTHON_EXECUTABLE, '-B', SANDBOX_ENTRY_PATH)


def _validate_runtime_environment(runtime_source_path: Path, python_environment_path: Path) -> None:
    from workflow.domains.hermes_agent.independent_prepare import independent_environment_for_runtime

    verify_hermes_runtime_integrity(runtime_source_path)
    if (
        python_environment_path != independent_environment_for_runtime(runtime_source_path)
        or python_environment_path.is_symlink()
        or not (python_environment_path / ENVIRONMENT_PYTHON_PATH).is_file()
    ):
        raise ValueError('Hermes 독립 실행 환경 경로 오류')


def _is_owner_private(path_stat_result: os.stat_result) -> bool:
    return path_stat_result.st_uid == os.geteuid() and (stat.S_IMODE(path_stat_result.st_mode) & 0o077) == 0


def _validate_private_directory(private_directory_path: Path) -> None:
    directory_stat_result = private_directory_path.lstat()
    if not stat.S_ISDIR(directory_stat_result.st_mode) or not _is_owner_private(directory_stat_result):
        raise ValueError('Hermes 격리 경로는 소유자 전용이어야 합니다.')


def _validate_socket_mount(source_socket_path: Path) -> None:
    _validate_private_directory(source_socket_path.parent)
    socket_stat_result = source_socket_path.lstat()
    if not stat.S_ISSOCK(socket_stat_result.st_mode) or not _is_owner_private(socket_stat_result):
        raise ValueError('Hermes 핸드오프 소켓 권한 오류')


def _read_sealed_config(config_file_descriptor: int) -> dict:
    """파일 위치를 변경하지 않고 봉인 여부와 실제 마운트할 설정의 정책을 확인한다."""
    import yaml

    current_file_seals = fcntl.fcntl(config_file_descriptor, fcntl.F_GET_SEALS)
    if current_file_seals & REQUIRED_CONFIG_SEALS != REQUIRED_CONFIG_SEALS:
        raise ValueError('봉인된 Hermes 설정이 필요합니다.')
    sealed_config_bytes = os.pread(config_file_descriptor, MAX_BYTES + 1, 0)
    if len(sealed_config_bytes) > MAX_BYTES:
        raise ValueError('Hermes 설정 크기 초과')
    _validate_runtime_policy_bytes(sealed_config_bytes)
    return yaml.safe_load(sealed_config_bytes)


def _validated_bridge_directory(sealed_runtime_config: dict, readonly_bridge) -> Path | None:
    """디렉터리 전체가 노출되므로 지정된 소켓 하나만 있는 경우에만 마운트를 허용한다."""
    try:
        readonly_server_enabled = validate_readonly_mcp_config(sealed_runtime_config)
    except RuntimeError as config_validation_error:
        raise ValueError(str(config_validation_error)) from config_validation_error
    if readonly_bridge is None:
        if readonly_server_enabled:
            raise ValueError('조회 MCP 브리지 없이 활성화할 수 없습니다.')
        return None
    if not readonly_server_enabled:
        raise ValueError('조회 MCP 설정과 브리지가 일치하지 않습니다.')

    bridge_socket_path = Path(readonly_bridge)
    if not bridge_socket_path.is_absolute() or bridge_socket_path.name != READONLY_BRIDGE_SOCKET_NAME:
        raise ValueError('조회 MCP 브리지 소켓 권한 오류')
    _validate_socket_mount(bridge_socket_path)
    if {entry.name for entry in bridge_socket_path.parent.iterdir()} != {READONLY_BRIDGE_SOCKET_NAME}:
        raise ValueError('조회 MCP 전용 디렉터리에 다른 파일이 있습니다.')
    return bridge_socket_path.parent


def _build_mount_options(runtime, environment, home, provision_path, config_fd, bridge_mount_directory):
    """홈을 먼저 연결한 뒤 config.yaml만 봉인된 읽기 전용 설정으로 덮는다."""
    helper_source_directory = Path(__file__).resolve().parent
    sandbox_mount_options = []
    for system_library_path in SYSTEM_LIBRARY_PATHS:
        sandbox_mount_options.extend([READ_ONLY_BIND, system_library_path, system_library_path])
    sandbox_mount_options.extend([
        READ_ONLY_BIND, str(runtime), SANDBOX_RUNTIME_PATH,
        READ_ONLY_BIND, str(environment), SANDBOX_ENVIRONMENT_PATH,
        WRITABLE_HOME_BIND, str(home), SANDBOX_HOME_PATH,
        SEALED_CONFIG_BIND, str(config_fd), f'{SANDBOX_HOME_PATH}/{HERMES_CONFIG_NAME}',
        *CREATE_CONTROL_DIRECTORY,
    ])
    for helper_file_name, sandbox_target_path in SANDBOX_CONTROL_FILES:
        sandbox_mount_options.extend([READ_ONLY_BIND, str(helper_source_directory / helper_file_name), sandbox_target_path])
    sandbox_mount_options.extend([READ_ONLY_BIND, str(provision_path), PROVISION_SOCKET_PATH])
    if bridge_mount_directory is not None:
        readonly_server_source = helper_source_directory.parents[2] / READONLY_SERVER_SOURCE
        sandbox_mount_options.extend([
            READ_ONLY_BIND, str(bridge_mount_directory), READONLY_BRIDGE_TARGET,
            READ_ONLY_BIND, str(readonly_server_source), READONLY_MCP_SCRIPT,
        ])
    return sandbox_mount_options


def build_sandbox_command(runtime, environment, home, provision_path, config_fd, info_fd, *, readonly_bridge=None):
    """검증한 경로로 실행 인자를 만든다. 설정 fd는 처음으로 되감고 두 fd 모두 호출자가 관리한다."""
    runtime, environment, home, provision_path = map(Path, (runtime, environment, home, provision_path))
    if (
        not all(path.is_absolute() for path in (runtime, environment, home, provision_path))
        or type(config_fd) is not int or type(info_fd) is not int
        or config_fd < 0 or info_fd < 0 or config_fd == info_fd
    ):
        raise ValueError('Hermes 격리 기동 경로 또는 fd 오류')
    _validate_runtime_environment(runtime, environment)
    _validate_private_directory(home)
    _validate_socket_mount(provision_path)
    sealed_runtime_config = _read_sealed_config(config_fd)
    bridge_mount_directory = _validated_bridge_directory(sealed_runtime_config, readonly_bridge)
    os.lseek(config_fd, 0, os.SEEK_SET)

    bubblewrap_executable_path = shutil.which(BUBBLEWRAP_EXECUTABLE_NAME)
    if not bubblewrap_executable_path:
        raise ValueError('bubblewrap을 찾을 수 없습니다.')
    return [
        bubblewrap_executable_path, *REQUIRED_ISOLATION_OPTIONS,
        *_build_mount_options(runtime, environment, home, provision_path, config_fd, bridge_mount_directory),
        *SANDBOX_RUNTIME_OPTIONS, SANDBOX_INFO_OPTION, str(info_fd), *SANDBOX_ENTRY_COMMAND,
    ]
