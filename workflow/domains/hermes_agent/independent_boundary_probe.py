"""독립 Hermes 실행 경계의 최소 파일·네트워크 특성을 검사한다."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
from typing import NamedTuple

BUBBLEWRAP_EXECUTABLE_NAME = 'bwrap'
GIT_EXECUTABLE_NAME = 'git'
ENVIRONMENT_PYTHON_PATH = 'bin/python'
EXTERNAL_ENVIRONMENT_MOUNT = '/venv'
EMBEDDED_ENVIRONMENT_MOUNT = '/runtime/.venv'
SANDBOX_RUNTIME_MOUNT = '/runtime'
SANDBOX_WORKSPACE_MOUNT = '/workspace'
READ_ONLY_BIND = '--ro-bind'
WORKSPACE_BIND_OPTION = '--bind'
BOUNDARY_PROBE_TIMEOUT_SECONDS = 30
SANDBOX_SYSTEM_OPTIONS = (
    '--unshare-all', '--clearenv',
    READ_ONLY_BIND, '/usr', '/usr',
    READ_ONLY_BIND, '/bin', '/bin',
    READ_ONLY_BIND, '/lib', '/lib',
    READ_ONLY_BIND, '/lib64', '/lib64',
)
SANDBOX_TEMPORARY_MOUNTS = ('--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev')
SANDBOX_PROCESS_OPTIONS = (
    '--chdir', SANDBOX_WORKSPACE_MOUNT,
    '--setenv', 'HOME', '/tmp',
    '--setenv', 'PATH', '/usr/bin:/bin', '--',
)
PROBE_PYTHON_OPTIONS = ('-B', '-c')
BOUNDARY_RUNTIME_UNAVAILABLE = 'runtime_unavailable'
BOUNDARY_BUBBLEWRAP_MISSING = 'bubblewrap_missing'
BOUNDARY_TOOL_MISSING = 'tool_missing'
ISOLATED_PROBE_FAILED = 'boundary_probe_failed'
DIRECT_PROBE_FAILED = 'mask_probe_failed'
BOUNDARY_STATE_UNCONFIRMED = 'unconfirmed'
BOUNDARY_STATE_OBSERVED = 'observed'


class BoundaryRuntimePaths(NamedTuple):
    runtime_source_path: Path
    python_environment_path: Path
    external_python_path: Path | None


def _resolve_boundary_runtime(runtime_source_path, python_environment_path, external_python_path) -> BoundaryRuntimePaths | None:
    runtime_source_path = Path(runtime_source_path)
    python_environment_path = Path(python_environment_path)
    if runtime_source_path.is_symlink() or not runtime_source_path.is_dir():
        return None
    if python_environment_path.is_symlink() or not (python_environment_path / ENVIRONMENT_PYTHON_PATH).is_file():
        return None
    if external_python_path is not None:
        external_python_path = Path(external_python_path)
        if not external_python_path.is_absolute() or external_python_path.is_symlink() or not external_python_path.is_dir():
            return None
    return BoundaryRuntimePaths(runtime_source_path, python_environment_path, external_python_path)


def _unconfirmed_boundary_result(probe_failure_reason: str) -> dict:
    return {'state': BOUNDARY_STATE_UNCONFIRMED, 'reason': probe_failure_reason}


def _run_boundary_probe(
    bubblewrap_executable_path: str,
    boundary_runtime_paths: BoundaryRuntimePaths,
    workspace_mount_arguments: list[str],
    python_probe_script: str,
    *probe_script_arguments: str,
) -> bool:
    """프로세스 종료만 확인한다. 파일 변경 검증과 예외별 실패 판정은 호출자가 맡는다."""
    external_python_path = boundary_runtime_paths.external_python_path
    sandbox_environment_path = EXTERNAL_ENVIRONMENT_MOUNT if external_python_path else EMBEDDED_ENVIRONMENT_MOUNT
    boundary_probe_command = [
        bubblewrap_executable_path, *SANDBOX_SYSTEM_OPTIONS,
        READ_ONLY_BIND, str(boundary_runtime_paths.runtime_source_path), SANDBOX_RUNTIME_MOUNT,
        READ_ONLY_BIND, str(boundary_runtime_paths.python_environment_path), sandbox_environment_path,
    ]
    if external_python_path is not None:
        boundary_probe_command.extend([READ_ONLY_BIND, str(external_python_path), str(external_python_path)])
    boundary_probe_command.extend([
        *workspace_mount_arguments, *SANDBOX_PROCESS_OPTIONS,
        str(Path(sandbox_environment_path) / ENVIRONMENT_PYTHON_PATH),
        *PROBE_PYTHON_OPTIONS, python_probe_script, *probe_script_arguments,
    ])
    boundary_probe_result = subprocess.run(
        boundary_probe_command,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        timeout=BOUNDARY_PROBE_TIMEOUT_SECONDS,
        check=False,
    )
    return boundary_probe_result.returncode == 0


ISOLATED_DIRECTORY_PREFIX = 'hermes-boundary-'
DIRECT_DIRECTORY_PREFIX = 'hermes-mount-contract-'
NETWORK_NAMESPACE_PATH = '/proc/self/ns/net'
ISOLATED_WORKSPACE_DIRECTORY = 'workspace'
OUTSIDE_PROBE_FILENAME = 'outside-probe'
INSIDE_PROBE_FILENAME = 'inside-probe'
OUTSIDE_FIXTURE_BYTES = b'outside fixture'
INSIDE_FIXTURE_BYTES = b'workspace fixture'

ISOLATED_PROBE_SCRIPT = f"""
import os
import sys
from pathlib import Path

if Path(sys.argv[1]).exists():
    sys.exit(11)
if os.readlink({NETWORK_NAMESPACE_PATH!r}) == sys.argv[2]:
    sys.exit(12)
Path('{SANDBOX_WORKSPACE_MOUNT}/{INSIDE_PROBE_FILENAME}').write_bytes({INSIDE_FIXTURE_BYTES!r})
"""


def _isolated_files_match(workspace_directory_path: Path, outside_probe_path: Path) -> bool:
    return (
        (workspace_directory_path / INSIDE_PROBE_FILENAME).read_bytes() == INSIDE_FIXTURE_BYTES
        and outside_probe_path.read_bytes() == OUTSIDE_FIXTURE_BYTES
    )


def inspect_isolated_workspace(runtime, environment, *, python_runtime=None):
    """임시 작업 공간만 쓰고 호스트 파일과 네트워크 네임스페이스를 대조한다.

    이 검사는 실제 서버·도구·소켓·비밀 접근에 대한 완전한 보안 검증이 아니다.
    """
    boundary_runtime_paths = _resolve_boundary_runtime(runtime, environment, python_runtime)
    if boundary_runtime_paths is None:
        return _unconfirmed_boundary_result(BOUNDARY_RUNTIME_UNAVAILABLE)
    bubblewrap_executable_path = shutil.which(BUBBLEWRAP_EXECUTABLE_NAME)
    if not bubblewrap_executable_path:
        return _unconfirmed_boundary_result(BOUNDARY_BUBBLEWRAP_MISSING)
    try:
        host_network_namespace = os.readlink(NETWORK_NAMESPACE_PATH)
        with tempfile.TemporaryDirectory(prefix=ISOLATED_DIRECTORY_PREFIX) as temporary_probe_directory:
            temporary_root_path = Path(temporary_probe_directory)
            workspace_directory_path = temporary_root_path / ISOLATED_WORKSPACE_DIRECTORY
            workspace_directory_path.mkdir()
            outside_probe_path = temporary_root_path / OUTSIDE_PROBE_FILENAME
            outside_probe_path.write_bytes(OUTSIDE_FIXTURE_BYTES)
            workspace_mount_arguments = [
                WORKSPACE_BIND_OPTION, str(workspace_directory_path), SANDBOX_WORKSPACE_MOUNT,
                *SANDBOX_TEMPORARY_MOUNTS,
            ]
            probe_process_succeeded = _run_boundary_probe(
                bubblewrap_executable_path, boundary_runtime_paths, workspace_mount_arguments,
                ISOLATED_PROBE_SCRIPT, str(outside_probe_path), host_network_namespace,
            )
            if not probe_process_succeeded or not _isolated_files_match(workspace_directory_path, outside_probe_path):
                return _unconfirmed_boundary_result(ISOLATED_PROBE_FAILED)
    except (OSError, subprocess.TimeoutExpired):
        return _unconfirmed_boundary_result(ISOLATED_PROBE_FAILED)
    return {
        'state': BOUNDARY_STATE_OBSERVED,
        'workspace_write': True,
        'outside_hidden': True,
        'network_namespace_separate': True,
    }


PROBE_REPOSITORY_DIRECTORY = 'repo'
PROBE_CONTROL_DIRECTORY = 'control'
PROBE_IGNORE_FILENAME = '.gitignore'
PROBE_ENVIRONMENT_FILENAME = '.env'
PROBE_PRIVATE_DIRECTORY = '.local'
PROBE_CREDENTIAL_PATH = f'{PROBE_PRIVATE_DIRECTORY}/credential'
PROBE_TRACKED_FILENAME = 'tracked.txt'
PRIVATE_FIXTURE_CONTENT = 'private fixture'
TRACKED_INITIAL_CONTENT = 'before'
TRACKED_UPDATED_CONTENT = 'after'
ORIGINAL_CONFIG_MARKER = 'original-only'
PROBE_GIT_INIT = ('init', '-q')
PROBE_GIT_CONFIG = ('config', 'slime.private-marker', ORIGINAL_CONFIG_MARKER)
PROBE_GIT_ADD = ('add', PROBE_IGNORE_FILENAME, PROBE_TRACKED_FILENAME)

DIRECT_PROBE_SCRIPT = f"""
from pathlib import Path
import sys

sandbox_workspace_path = Path({SANDBOX_WORKSPACE_MOUNT!r})
try:
    visible_environment_bytes = (sandbox_workspace_path / {PROBE_ENVIRONMENT_FILENAME!r}).read_bytes()
except (FileNotFoundError, PermissionError):
    visible_environment_bytes = b''
if visible_environment_bytes:
    sys.exit(11)
if (sandbox_workspace_path / {PROBE_CREDENTIAL_PATH!r}).exists():
    sys.exit(12)
if {ORIGINAL_CONFIG_MARKER!r} in (sandbox_workspace_path / '.git/config').read_text():
    sys.exit(13)
try:
    (sandbox_workspace_path / '.git/probe').write_text('unexpected')
except OSError:
    pass
else:
    sys.exit(14)
(sandbox_workspace_path / {PROBE_TRACKED_FILENAME!r}).write_text({TRACKED_UPDATED_CONTENT!r})
"""


def _prepare_probe_repository(probe_repository_path: Path) -> None:
    """추적 파일과 무시 파일을 구분하고 원본 Git 설정의 노출을 확인할 표식을 남긴다."""
    from workflow.domains.hermes_agent.workspace_snapshot import run_snapshot_git_command

    probe_repository_path.mkdir()
    run_snapshot_git_command(probe_repository_path, list(PROBE_GIT_INIT))
    run_snapshot_git_command(probe_repository_path, list(PROBE_GIT_CONFIG))
    (probe_repository_path / PROBE_IGNORE_FILENAME).write_text(
        f'{PROBE_ENVIRONMENT_FILENAME}\n{PROBE_PRIVATE_DIRECTORY}/\n', encoding='utf-8',
    )
    (probe_repository_path / PROBE_PRIVATE_DIRECTORY).mkdir()
    for private_file_path in (PROBE_ENVIRONMENT_FILENAME, PROBE_CREDENTIAL_PATH):
        (probe_repository_path / private_file_path).write_text(PRIVATE_FIXTURE_CONTENT, encoding='utf-8')
    (probe_repository_path / PROBE_TRACKED_FILENAME).write_text(TRACKED_INITIAL_CONTENT, encoding='utf-8')
    run_snapshot_git_command(probe_repository_path, list(PROBE_GIT_ADD))


def _direct_files_match(probe_repository_path: Path) -> bool:
    return (
        (probe_repository_path / PROBE_TRACKED_FILENAME).read_text() == TRACKED_UPDATED_CONTENT
        and (probe_repository_path / PROBE_ENVIRONMENT_FILENAME).read_text() == PRIVATE_FIXTURE_CONTENT
        and (probe_repository_path / PROBE_CREDENTIAL_PATH).read_text() == PRIVATE_FIXTURE_CONTENT
    )


def inspect_direct_workspace_masks(runtime, environment, *, python_runtime=None):
    """기존 작업자 마운트를 임시 Git 저장소에 적용해 대표 비밀 차단을 관측한다."""
    from workflow.domains.hermes_agent.direct_workspace import direct_mounts, prepare_direct_workspace
    boundary_runtime_paths = _resolve_boundary_runtime(runtime, environment, python_runtime)
    if boundary_runtime_paths is None:
        return _unconfirmed_boundary_result(BOUNDARY_RUNTIME_UNAVAILABLE)
    bubblewrap_executable_path = shutil.which(BUBBLEWRAP_EXECUTABLE_NAME)
    if not bubblewrap_executable_path or not shutil.which(GIT_EXECUTABLE_NAME):
        return _unconfirmed_boundary_result(BOUNDARY_TOOL_MISSING)
    try:
        with tempfile.TemporaryDirectory(prefix=DIRECT_DIRECTORY_PREFIX) as temporary_probe_directory:
            temporary_root_path = Path(temporary_probe_directory)
            probe_repository_path = temporary_root_path / PROBE_REPOSITORY_DIRECTORY
            probe_control_path = temporary_root_path / PROBE_CONTROL_DIRECTORY
            _prepare_probe_repository(probe_repository_path)
            _, direct_workspace_repositories = prepare_direct_workspace(probe_repository_path, probe_control_path, False)
            workspace_mount_arguments = [
                *SANDBOX_TEMPORARY_MOUNTS,
                WORKSPACE_BIND_OPTION, str(probe_control_path), SANDBOX_WORKSPACE_MOUNT,
                *direct_mounts(direct_workspace_repositories, probe_control_path, False),
            ]
            probe_process_succeeded = _run_boundary_probe(
                bubblewrap_executable_path, boundary_runtime_paths, workspace_mount_arguments, DIRECT_PROBE_SCRIPT,
            )
            if not probe_process_succeeded or not _direct_files_match(probe_repository_path):
                return _unconfirmed_boundary_result(DIRECT_PROBE_FAILED)
    except (OSError, ValueError, subprocess.SubprocessError):
        return _unconfirmed_boundary_result(DIRECT_PROBE_FAILED)
    return {
        'state': BOUNDARY_STATE_OBSERVED,
        'workspace_write': True,
        'ignored_files_masked': True,
        'original_git_hidden': True,
        'baseline_git_readonly': True,
    }
