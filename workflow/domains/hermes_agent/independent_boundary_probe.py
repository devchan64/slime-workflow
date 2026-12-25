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
        host_net = os.readlink('/proc/self/ns/net')
        with tempfile.TemporaryDirectory(prefix='hermes-boundary-') as directory:
            root = Path(directory)
            workspace = root / 'workspace'
            workspace.mkdir()
            outside = root / 'outside-probe'
            outside.write_bytes(b'outside fixture')
            program = r'''
import os, sys
from pathlib import Path
if Path(sys.argv[1]).exists():
    sys.exit(11)
if os.readlink('/proc/self/ns/net') == sys.argv[2]:
    sys.exit(12)
Path('/workspace/inside-probe').write_bytes(b'workspace fixture')
'''
            workspace_mount_arguments = [
                WORKSPACE_BIND_OPTION, str(workspace), SANDBOX_WORKSPACE_MOUNT,
                *SANDBOX_TEMPORARY_MOUNTS,
            ]
            probe_process_succeeded = _run_boundary_probe(
                bubblewrap_executable_path, boundary_runtime_paths, workspace_mount_arguments, program, str(outside), host_net,
            )
            if (not probe_process_succeeded or (workspace / 'inside-probe').read_bytes() != b'workspace fixture'
                    or outside.read_bytes() != b'outside fixture'):
                return _unconfirmed_boundary_result(ISOLATED_PROBE_FAILED)
    except (OSError, subprocess.TimeoutExpired):
        return _unconfirmed_boundary_result(ISOLATED_PROBE_FAILED)
    return {'state': BOUNDARY_STATE_OBSERVED, 'workspace_write': True, 'outside_hidden': True, 'network_namespace_separate': True}


def inspect_direct_workspace_masks(runtime, environment, *, python_runtime=None):
    """기존 작업자 마운트를 임시 Git 저장소에 적용해 대표 비밀 차단을 관측한다."""
    from workflow.domains.hermes_agent.direct_workspace import direct_mounts, prepare_direct_workspace
    from workflow.domains.hermes_agent.workspace_snapshot import run_snapshot_git_command
    boundary_runtime_paths = _resolve_boundary_runtime(runtime, environment, python_runtime)
    if boundary_runtime_paths is None:
        return _unconfirmed_boundary_result(BOUNDARY_RUNTIME_UNAVAILABLE)
    bubblewrap_executable_path = shutil.which(BUBBLEWRAP_EXECUTABLE_NAME)
    if not bubblewrap_executable_path or not shutil.which(GIT_EXECUTABLE_NAME):
        return _unconfirmed_boundary_result(BOUNDARY_TOOL_MISSING)
    try:
        with tempfile.TemporaryDirectory(prefix='hermes-mount-contract-') as directory:
            root = Path(directory)
            repo, control = root / 'repo', root / 'control'
            repo.mkdir()
            run_snapshot_git_command(repo, ['init', '-q'])
            run_snapshot_git_command(repo, ['config', 'slime.private-marker', 'original-only'])
            (repo / '.gitignore').write_text('.env\n.local/\n', encoding='utf-8')
            (repo / '.env').write_text('private fixture', encoding='utf-8')
            (repo / '.local').mkdir()
            (repo / '.local/credential').write_text('private fixture', encoding='utf-8')
            (repo / 'tracked.txt').write_text('before', encoding='utf-8')
            run_snapshot_git_command(repo, ['add', '.gitignore', 'tracked.txt'])
            _, repos = prepare_direct_workspace(repo, control, False)
            mounts = direct_mounts(repos, control, False)
            program = r'''
from pathlib import Path
import sys
try:
    visible = Path('/workspace/.env').read_bytes()
except (FileNotFoundError, PermissionError):
    visible = b''
if visible != b'': sys.exit(11)
if Path('/workspace/.local/credential').exists(): sys.exit(12)
if 'original-only' in Path('/workspace/.git/config').read_text(): sys.exit(13)
try:
    Path('/workspace/.git/probe').write_text('unexpected')
except OSError:
    pass
else:
    sys.exit(14)
Path('/workspace/tracked.txt').write_text('after')
'''
            workspace_mount_arguments = [
                *SANDBOX_TEMPORARY_MOUNTS,
                WORKSPACE_BIND_OPTION, str(control), SANDBOX_WORKSPACE_MOUNT,
                *mounts,
            ]
            probe_process_succeeded = _run_boundary_probe(
                bubblewrap_executable_path, boundary_runtime_paths, workspace_mount_arguments, program,
            )
            if (not probe_process_succeeded or (repo / 'tracked.txt').read_text() != 'after'
                    or (repo / '.env').read_text() != 'private fixture'
                    or (repo / '.local/credential').read_text() != 'private fixture'):
                return _unconfirmed_boundary_result(DIRECT_PROBE_FAILED)
    except (OSError, ValueError, subprocess.SubprocessError):
        return _unconfirmed_boundary_result(DIRECT_PROBE_FAILED)
    return {'state': BOUNDARY_STATE_OBSERVED, 'workspace_write': True, 'ignored_files_masked': True,
            'original_git_hidden': True, 'baseline_git_readonly': True}
