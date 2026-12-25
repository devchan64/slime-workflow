"""지정된 실행 환경에서 고정 Hermes의 유효 자동 계속 정책을 관측한다."""
import os
from pathlib import Path
import shutil
import subprocess

from workflow.domains.hermes_agent.independent_config_snapshot import UnsealedConfigError, read_sealed_config
from workflow.domains.hermes_agent.independent_policy_probes import (
    HOME_POLICY_PROGRAM, ISOLATED_POLICY_PROGRAM, SEALED_POLICY_PROGRAM,
    PROBE_EXIT_DISABLED, PROBE_EXIT_ENABLED, PROBE_EXIT_OVERLAY, PROBE_EXIT_PROFILE_MISMATCH,
    PROBE_EXIT_CONFIG_BACKEND,
)
from workflow.domains.hermes_agent.independent_sandbox_command import (
    ENVIRONMENT_PYTHON_PATH, READ_ONLY_BIND, SANDBOX_ENVIRONMENT_PATH, SANDBOX_HOME_PATH,
    SEALED_CONFIG_BIND, SYSTEM_LIBRARY_PATHS,
)
from workflow.domains.hermes_agent.independent_sandbox_entry import (
    HERMES_CONFIG_NAME, HERMES_HOME_VARIABLE, SANDBOX_PYTHON_EXECUTABLE, SANDBOX_RUNTIME_PATH,
)
from workflow.domains.hermes_agent.independent_sandbox_launch import BUBBLEWRAP_EXECUTABLE_NAME, REQUIRED_ISOLATION_OPTIONS
from workflow.domains.hermes_agent.runtime_home import validate_runtime_policy

POLICY_STATE_UNCONFIRMED = 'unconfirmed'
POLICY_STATE_DISABLED = 'observed_disabled'
POLICY_STATE_ENABLED = 'enabled'
EFFECTIVE_AUTO_CONTINUE = 'effective_auto_continue'
POLICY_INSPECTION_FAILED = 'inspection_failed'
RAW_POLICY_INVALID = 'raw_policy'
SEALED_CONFIG_MISSING = 'config_unsealed'
POLICY_RUNTIME_UNAVAILABLE = 'runtime_unavailable'
POLICY_BUBBLEWRAP_MISSING = 'bubblewrap_missing'
SEALED_PROBE_FAILURES = {
    PROBE_EXIT_OVERLAY: 'managed_or_worker_overlay',
    PROBE_EXIT_PROFILE_MISMATCH: 'profile_mismatch',
    PROBE_EXIT_CONFIG_BACKEND: 'config_backend',
}
LOCAL_PROBE_TIMEOUT_SECONDS = 20
ISOLATED_PROBE_TIMEOUT_SECONDS = 30
PYTHON_PROBE_FLAGS = ('-B', '-c')
ISOLATED_HOME_OPTIONS = ('--tmpfs', '/tmp', '--dir', SANDBOX_HOME_PATH)
ISOLATED_EXECUTION_OPTIONS = (
    '--proc', '/proc', '--dev', '/dev', '--chdir', SANDBOX_RUNTIME_PATH,
    '--setenv', 'HOME', '/tmp', '--setenv', HERMES_HOME_VARIABLE, SANDBOX_HOME_PATH,
    '--setenv', 'PATH', '/usr/bin:/bin', '--', SANDBOX_PYTHON_EXECUTABLE,
)


def _unconfirmed_policy_result(policy_failure_reason: str) -> dict:
    return {'state': POLICY_STATE_UNCONFIRMED, 'reason': policy_failure_reason}


def _valid_launch_environment(launch_environment_values) -> bool:
    return (
        isinstance(launch_environment_values, dict)
        and all(isinstance(key, str) and isinstance(value, str) for key, value in launch_environment_values.items())
        and bool(launch_environment_values.get(HERMES_HOME_VARIABLE))
    )


def _snapshot_failure_reason(config_file_descriptor: int) -> str | None:
    try:
        read_sealed_config(config_file_descriptor)
    except UnsealedConfigError:
        return SEALED_CONFIG_MISSING
    except (OSError, ValueError):
        return RAW_POLICY_INVALID
    return None


def _run_policy_probe(probe_command_arguments, *, probe_timeout_seconds, exit_failure_reasons=None, **process_options):
    """설정값이 포함될 수 있는 표준 출력과 오류는 버리고 종료 코드만 해석한다."""
    try:
        completed_policy_probe = subprocess.run(
            probe_command_arguments, **process_options, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=probe_timeout_seconds, check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return _unconfirmed_policy_result(POLICY_INSPECTION_FAILED)
    probe_exit_code = completed_policy_probe.returncode
    if probe_exit_code == PROBE_EXIT_DISABLED:
        return {'state': POLICY_STATE_DISABLED}
    if probe_exit_code == PROBE_EXIT_ENABLED:
        return {'state': POLICY_STATE_ENABLED, 'reason': EFFECTIVE_AUTO_CONTINUE}
    # 봉인 fd를 직접 읽는 검사만 관리 설정·프로필·백엔드 실패를 구분해 반환한다.
    if exit_failure_reasons and probe_exit_code in exit_failure_reasons:
        return _unconfirmed_policy_result(exit_failure_reasons[probe_exit_code])
    return _unconfirmed_policy_result(POLICY_INSPECTION_FAILED)


def _isolated_probe_command(bubblewrap_executable_path, runtime_source_path, python_environment_path, config_file_descriptor):
    """서버 기동과 달리 홈은 빈 디렉터리로 만들고 봉인 설정만 마운트한다."""
    probe_command_arguments = [bubblewrap_executable_path, *REQUIRED_ISOLATION_OPTIONS]
    for system_library_path in SYSTEM_LIBRARY_PATHS:
        probe_command_arguments.extend([READ_ONLY_BIND, system_library_path, system_library_path])
    probe_command_arguments.extend([
        READ_ONLY_BIND, str(runtime_source_path), SANDBOX_RUNTIME_PATH,
        READ_ONLY_BIND, str(python_environment_path), SANDBOX_ENVIRONMENT_PATH,
        *ISOLATED_HOME_OPTIONS,
        SEALED_CONFIG_BIND, str(config_file_descriptor), f'{SANDBOX_HOME_PATH}/{HERMES_CONFIG_NAME}',
        *ISOLATED_EXECUTION_OPTIONS, *PYTHON_PROBE_FLAGS, ISOLATED_POLICY_PROGRAM,
    ])
    return probe_command_arguments


def inspect_isolated_snapshot_policy(fd, runtime, environment):
    """호출자가 독점한 fd를 되감아 격리 환경에서 검사한다. fd는 호출자가 닫는다.

    작업 공간·비밀·모델·통신 마운트는 포함하지 않으므로 결과는 기동 허가가 아니다.
    """
    if type(fd) is not int:
        raise ValueError('봉인된 설정 파일 식별자가 필요합니다.')
    runtime_source_path = Path(runtime)
    python_environment_path = Path(environment)
    if (
        runtime_source_path.is_symlink() or python_environment_path.is_symlink()
        or not (python_environment_path / ENVIRONMENT_PYTHON_PATH).is_file()
        or not runtime_source_path.is_dir()
    ):
        return _unconfirmed_policy_result(POLICY_RUNTIME_UNAVAILABLE)
    bubblewrap_executable_path = shutil.which(BUBBLEWRAP_EXECUTABLE_NAME)
    if not bubblewrap_executable_path:
        return _unconfirmed_policy_result(POLICY_BUBBLEWRAP_MISSING)
    snapshot_failure_reason = _snapshot_failure_reason(fd)
    if snapshot_failure_reason is not None:
        return _unconfirmed_policy_result(snapshot_failure_reason)
    try:
        os.lseek(fd, 0, os.SEEK_SET)
    except OSError:
        return _unconfirmed_policy_result(RAW_POLICY_INVALID)
    try:
        probe_command_arguments = _isolated_probe_command(
            bubblewrap_executable_path, runtime_source_path, python_environment_path, fd
        )
        return _run_policy_probe(
            probe_command_arguments, pass_fds=(fd,), probe_timeout_seconds=ISOLATED_PROBE_TIMEOUT_SECONDS
        )
    finally:
        try:
            os.lseek(fd, 0, os.SEEK_SET)
        except OSError:
            pass


def inspect_sealed_auto_continue(fd, python, runtime, launch_env):
    """지정 환경에서 봉인 설정을 검사한다. 관리 범위나 비파일 설정 백엔드가 있으면 거절한다.

    pread로 읽어 호출자의 파일 위치를 유지한다. 실제 기동 시 동일한 격리를 보장하지 않는다.
    """
    if type(fd) is not int or not _valid_launch_environment(launch_env):
        raise ValueError('봉인된 설정 또는 실행 환경 오류')
    snapshot_failure_reason = _snapshot_failure_reason(fd)
    if snapshot_failure_reason is not None:
        return _unconfirmed_policy_result(snapshot_failure_reason)
    return _run_policy_probe(
        [str(python), *PYTHON_PROBE_FLAGS, SEALED_POLICY_PROGRAM, str(fd)],
        cwd=runtime, env=launch_env, pass_fds=(fd,), probe_timeout_seconds=LOCAL_PROBE_TIMEOUT_SECONDS,
        exit_failure_reasons=SEALED_PROBE_FAILURES,
    )


def inspect_effective_auto_continue(python, runtime, home, launch_env):
    """운영 홈과 지정 환경의 관측값만 반환한다. 프로필·환경·관리 설정이 달라지면 다시 검사해야 한다."""
    runtime_home_path = Path(home)
    if not _valid_launch_environment(launch_env) or Path(launch_env[HERMES_HOME_VARIABLE]) != runtime_home_path:
        raise ValueError('Hermes 실행 환경 또는 운영 홈이 다릅니다.')
    try:
        validate_runtime_policy(runtime_home_path)
    except (OSError, ValueError):
        return _unconfirmed_policy_result(RAW_POLICY_INVALID)
    return _run_policy_probe(
        [str(Path(python)), *PYTHON_PROBE_FLAGS, HOME_POLICY_PROGRAM, str(runtime_home_path)],
        cwd=Path(runtime), env=launch_env, probe_timeout_seconds=LOCAL_PROBE_TIMEOUT_SECONDS,
    )
