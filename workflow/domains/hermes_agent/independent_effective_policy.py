"""지정된 실행 환경에서 고정 Hermes의 유효 자동 계속 정책을 관측한다."""
from pathlib import Path
import fcntl
import os
import shutil
import subprocess

from workflow.domains.hermes_agent.runtime_home import MAX_BYTES, _validate_runtime_policy_bytes, validate_runtime_policy


def inspect_isolated_snapshot_policy(fd, runtime, environment):
    """봉인 설정을 최소 bubblewrap에서 읽어 자동 계속 정책을 관측한다.

    fd는 호출자가 독점 사용하며 닫는다. 실제 서버의 작업 공간·비밀·모델·
    통신 마운트는 포함하지 않으므로 결과는 기동 허가가 아니다.
    """
    if type(fd) is not int:
        raise ValueError('봉인된 설정 파일 식별자가 필요합니다.')
    runtime, environment = Path(runtime), Path(environment)
    if (runtime.is_symlink() or environment.is_symlink() or not (environment / 'bin/python').is_file()
            or not runtime.is_dir()):
        return {'state': 'unconfirmed', 'reason': 'runtime_unavailable'}
    executable = shutil.which('bwrap')
    if not executable:
        return {'state': 'unconfirmed', 'reason': 'bubblewrap_missing'}
    required = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
    try:
        if fcntl.fcntl(fd, fcntl.F_GET_SEALS) & required != required:
            return {'state': 'unconfirmed', 'reason': 'config_unsealed'}
        raw = os.pread(fd, MAX_BYTES + 1, 0)
        if len(raw) > MAX_BYTES:
            return {'state': 'unconfirmed', 'reason': 'raw_policy'}
        _validate_runtime_policy_bytes(raw)
        os.lseek(fd, 0, os.SEEK_SET)
    except (OSError, ValueError):
        return {'state': 'unconfirmed', 'reason': 'raw_policy'}
    program = r'''
from pathlib import Path
import sys
from unittest.mock import patch
import tui_gateway.server as server
from hermes_cli import managed_scope
from hermes_cli.config_effective import load_user_config_effective
from agent.safe_worker_policy import worker_config_snapshot
if managed_scope.get_managed_dir() is not None or worker_config_snapshot() is not None:
    sys.exit(11)
active = server._active_config_path()
if active != Path('/hermes/config.yaml'):
    sys.exit(12)
with patch('hermes_cli.config_backups.backup_config', return_value=None):
    effective = load_user_config_effective(active, fail_closed=True)
with patch.object(server, '_load_cfg', return_value=effective):
    sys.exit(10 if server._auto_continue_config()[0] else 0)
'''
    command = [executable, '--unshare-all', '--clearenv', '--ro-bind', '/usr', '/usr',
               '--ro-bind', '/bin', '/bin', '--ro-bind', '/lib', '/lib', '--ro-bind', '/lib64', '/lib64',
               '--ro-bind', str(runtime), '/runtime', '--ro-bind', str(environment), '/runtime/.venv',
               '--tmpfs', '/tmp', '--dir', '/hermes', '--ro-bind-data', str(fd), '/hermes/config.yaml',
               '--proc', '/proc', '--dev', '/dev', '--chdir', '/runtime',
               '--setenv', 'HOME', '/tmp', '--setenv', 'HERMES_HOME', '/hermes',
               '--setenv', 'PATH', '/usr/bin:/bin', '--', '/runtime/.venv/bin/python', '-B', '-c', program]
    try:
        result = subprocess.run(command, pass_fds=(fd,), stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return {'state': 'unconfirmed', 'reason': 'inspection_failed'}
    finally:
        try:
            os.lseek(fd, 0, os.SEEK_SET)
        except OSError:
            pass
    if result.returncode == 0:
        return {'state': 'observed_disabled'}
    if result.returncode == 10:
        return {'state': 'enabled', 'reason': 'effective_auto_continue'}
    return {'state': 'unconfirmed', 'reason': 'inspection_failed'}


def inspect_sealed_auto_continue(fd, python, runtime, launch_env):
    """봉인된 바이트와 지정 환경의 자동 계속 설정을 확인한다.

    관리 범위나 비파일 설정 백엔드가 있으면 거절한다. 관측은 이 프로세스의
    네임스페이스에 한정되며 실제 기동 시 동일 경계를 보장하지 않는다.
    """
    if (type(fd) is not int or not isinstance(launch_env, dict)
            or not all(isinstance(k, str) and isinstance(v, str) for k, v in launch_env.items())
            or not launch_env.get('HERMES_HOME')):
        raise ValueError('봉인된 설정 또는 실행 환경 오류')
    required = fcntl.F_SEAL_WRITE | fcntl.F_SEAL_GROW | fcntl.F_SEAL_SHRINK | fcntl.F_SEAL_SEAL
    try:
        if fcntl.fcntl(fd, fcntl.F_GET_SEALS) & required != required:
            return {'state': 'unconfirmed', 'reason': 'config_unsealed'}
        raw = os.pread(fd, MAX_BYTES + 1, 0)
        if len(raw) > MAX_BYTES:
            return {'state': 'unconfirmed', 'reason': 'raw_policy'}
        _validate_runtime_policy_bytes(raw)
    except (OSError, ValueError):
        return {'state': 'unconfirmed', 'reason': 'raw_policy'}
    program = r'''
from pathlib import Path
import os, sys
if os.environ.get('HERMES_CONFIG_BACKEND', '').strip().lower() not in ('', 'file'):
    sys.exit(13)
from unittest.mock import patch
import hermes_yaml
from hermes_cli import managed_scope
from hermes_cli.config_effective import _effective
from agent.safe_worker_policy import worker_config_snapshot
import tui_gateway.server as server
if os.environ.get('HERMES_CONFIG_BACKEND', '').strip().lower() not in ('', 'file'):
    sys.exit(13)
if managed_scope.get_managed_dir() is not None or worker_config_snapshot() is not None:
    sys.exit(11)
if server._active_config_path().resolve() != (Path(os.environ['HERMES_HOME']) / 'config.yaml').resolve():
    sys.exit(12)
raw = os.pread(int(sys.argv[1]), 1048577, 0)
config = hermes_yaml.safe_load(raw)
with patch.object(server, '_load_cfg', return_value=_effective(config)):
    sys.exit(10 if server._auto_continue_config()[0] else 0)
'''
    try:
        result = subprocess.run([str(python), '-B', '-c', program, str(fd)], cwd=runtime, env=launch_env,
                                pass_fds=(fd,), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return {'state': 'unconfirmed', 'reason': 'inspection_failed'}
    if result.returncode == 0:
        return {'state': 'observed_disabled'}
    if result.returncode == 10:
        return {'state': 'enabled', 'reason': 'effective_auto_continue'}
    reasons = {11: 'managed_or_worker_overlay', 12: 'profile_mismatch', 13: 'config_backend'}
    return {'state': 'unconfirmed', 'reason': reasons.get(result.returncode, 'inspection_failed')}


def inspect_effective_auto_continue(python, runtime, home, launch_env):
    """서버에 전달할 환경의 관측값만 반환한다. 시작 허가나 지속 보장은 아니다.

    프로필·환경·관리 설정이나 파일이 달라지면 결과는 무효다. 호출자가 실제
    실행 환경과 격리를 보장하고, 서버 기동 시 다시 확인해야 한다.
    """
    home, runtime, python = Path(home), Path(runtime), Path(python)
    if (not isinstance(launch_env, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in launch_env.items())
            or not launch_env.get('HERMES_HOME') or Path(launch_env['HERMES_HOME']) != home):
        raise ValueError('Hermes 실행 환경 또는 운영 홈이 다릅니다.')
    try:
        validate_runtime_policy(home)
    except (OSError, ValueError):
        return {'state': 'unconfirmed', 'reason': 'raw_policy'}
    program = r'''
from pathlib import Path
import sys
from unittest.mock import patch
import tui_gateway.server as server
from hermes_cli.config_effective import load_user_config_effective
expected = Path(sys.argv[1]) / 'config.yaml'
active = server._active_config_path()
if active.resolve() != expected.resolve():
    sys.exit(12)
with patch('hermes_cli.config_backups.backup_config', return_value=None):
    effective = load_user_config_effective(active, fail_closed=True)
with patch.object(server, '_load_cfg', return_value=effective):
    enabled = server._auto_continue_config()[0]
sys.exit(10 if enabled else 0)
'''
    try:
        result = subprocess.run([str(python), '-B', '-c', program, str(home)], cwd=runtime, env=launch_env,
                                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return {'state': 'unconfirmed', 'reason': 'inspection_failed'}
    if result.returncode == 0:
        return {'state': 'observed_disabled'}
    if result.returncode == 10:
        return {'state': 'enabled', 'reason': 'effective_auto_continue'}
    return {'state': 'unconfirmed', 'reason': 'inspection_failed'}
