"""독립 Hermes 실행 경계의 최소 파일·네트워크 특성을 검사한다."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def inspect_isolated_workspace(runtime, environment, *, python_runtime=None):
    """임시 작업 공간만 쓰고 호스트 파일과 네트워크 네임스페이스를 대조한다.

    이 검사는 실제 서버·도구·소켓·비밀 접근에 대한 완전한 보안 검증이 아니다.
    """
    runtime, environment = Path(runtime), Path(environment)
    if (runtime.is_symlink() or environment.is_symlink() or not runtime.is_dir()
            or not (environment / 'bin/python').is_file()):
        return {'state': 'unconfirmed', 'reason': 'runtime_unavailable'}
    if python_runtime is not None:
        python_runtime = Path(python_runtime)
        if not python_runtime.is_absolute() or python_runtime.is_symlink() or not python_runtime.is_dir():
            return {'state': 'unconfirmed', 'reason': 'runtime_unavailable'}
    executable = shutil.which('bwrap')
    if not executable:
        return {'state': 'unconfirmed', 'reason': 'bubblewrap_missing'}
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
            sandbox_venv = '/venv' if python_runtime is not None else '/runtime/.venv'
            command = [executable, '--unshare-all', '--clearenv', '--ro-bind', '/usr', '/usr',
                       '--ro-bind', '/bin', '/bin', '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
                       '--ro-bind', str(runtime), '/runtime', '--ro-bind', str(environment), sandbox_venv]
            if python_runtime is not None:
                command.extend(['--ro-bind', str(python_runtime), str(python_runtime)])
            command.extend([
                       '--bind', str(workspace), '/workspace', '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev',
                       '--chdir', '/workspace', '--setenv', 'HOME', '/tmp', '--setenv', 'PATH', '/usr/bin:/bin',
                       '--', sandbox_venv + '/bin/python', '-B', '-c', program, str(outside), host_net])
            result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=30, check=False)
            if (result.returncode != 0 or (workspace / 'inside-probe').read_bytes() != b'workspace fixture'
                    or outside.read_bytes() != b'outside fixture'):
                return {'state': 'unconfirmed', 'reason': 'boundary_probe_failed'}
    except (OSError, subprocess.TimeoutExpired):
        return {'state': 'unconfirmed', 'reason': 'boundary_probe_failed'}
    return {'state': 'observed', 'workspace_write': True, 'outside_hidden': True, 'network_namespace_separate': True}


def inspect_direct_workspace_masks(runtime, environment, *, python_runtime=None):
    """기존 작업자 마운트를 임시 Git 저장소에 적용해 대표 비밀 차단을 관측한다."""
    from workflow.domains.hermes_agent.direct_workspace import direct_mounts, prepare_direct_workspace
    from workflow.domains.hermes_agent.workspace_snapshot import run_snapshot_git_command
    runtime, environment = Path(runtime), Path(environment)
    if (runtime.is_symlink() or environment.is_symlink() or not runtime.is_dir()
            or not (environment / 'bin/python').is_file()):
        return {'state': 'unconfirmed', 'reason': 'runtime_unavailable'}
    if python_runtime is not None:
        python_runtime = Path(python_runtime)
        if not python_runtime.is_absolute() or python_runtime.is_symlink() or not python_runtime.is_dir():
            return {'state': 'unconfirmed', 'reason': 'runtime_unavailable'}
    executable = shutil.which('bwrap')
    if not executable or not shutil.which('git'):
        return {'state': 'unconfirmed', 'reason': 'tool_missing'}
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
            sandbox_venv = '/venv' if python_runtime is not None else '/runtime/.venv'
            command = [executable, '--unshare-all', '--clearenv', '--ro-bind', '/usr', '/usr',
                       '--ro-bind', '/bin', '/bin', '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
                       '--ro-bind', str(runtime), '/runtime', '--ro-bind', str(environment), sandbox_venv]
            if python_runtime is not None:
                command.extend(['--ro-bind', str(python_runtime), str(python_runtime)])
            command.extend([
                       '--tmpfs', '/tmp', '--proc', '/proc', '--dev', '/dev', '--bind', str(control), '/workspace',
                       *mounts, '--chdir', '/workspace', '--setenv', 'HOME', '/tmp', '--setenv', 'PATH', '/usr/bin:/bin',
                       '--', sandbox_venv + '/bin/python', '-B', '-c', program])
            result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                    stderr=subprocess.DEVNULL, timeout=30, check=False)
            if (result.returncode != 0 or (repo / 'tracked.txt').read_text() != 'after'
                    or (repo / '.env').read_text() != 'private fixture'
                    or (repo / '.local/credential').read_text() != 'private fixture'):
                return {'state': 'unconfirmed', 'reason': 'mask_probe_failed'}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {'state': 'unconfirmed', 'reason': 'mask_probe_failed'}
    return {'state': 'observed', 'workspace_write': True, 'ignored_files_masked': True,
            'original_git_hidden': True, 'baseline_git_readonly': True}
