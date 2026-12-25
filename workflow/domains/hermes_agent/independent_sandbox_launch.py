"""예약·프로세스 생성·검증된 핸드오프를 결합하는 비활성 기동 구성 요소.

호출자는 고정 소스와 실행 환경, 명령의 전체 마운트·네트워크·설정 경계를
검증해야 한다. 이 구성 요소는 운영 게이트웨이에 연결하지 않는다.
"""
from contextlib import ExitStack
import os
from pathlib import Path
import secrets
import subprocess

from workflow.domains.hermes_agent.independent_sandbox_handoff import handoff_started_sandbox
from workflow.domains.hermes_agent.independent_process import capture_owned_hermes_process

BUBBLEWRAP_EXECUTABLE_NAME = 'bwrap'
REQUIRED_ISOLATION_OPTIONS = ('--unshare-all', '--clearenv')
SANDBOX_INFO_OPTION = '--info-fd'
BARRIER_PYTHON_COMMAND = ('/usr/bin/python3', '-I', '-B', '-c')
BARRIER_EXECUTION_SIGNAL = b'G'
EXECUTABLE_PATH_VARIABLE = 'PATH'
BARRIER_EXECUTABLE_PATH = '/usr/bin:/bin'
PROCESS_TOKEN_VARIABLE = 'SLIME_HERMES_PROCESS_TOKEN'
LAUNCH_STATE_UNCONFIRMED = 'unconfirmed'
LAUNCH_STATE_PREPARED = 'prepared'
LAUNCH_NOT_STARTED = 'not_started'
PROCESS_SPAWN_UNCONFIRMED = 'spawn_unconfirmed'
SPAWN_RECORD_UNCONFIRMED = 'spawn_record_unconfirmed'
HANDOFF_REGISTRATION_UNCONFIRMED = 'handoff_or_registration_unconfirmed'
SANDBOX_HANDOFF_VERIFIED = 'handoff_verified'

# 부모가 리더 기록을 마치기 전에 사라지면 EOF를 받고 대상 명령을 실행하지 않는다.
_SPAWN_BARRIER = f'''import os, sys
gate_read_descriptor = int(sys.argv[1])
try:
    received_gate_signal = os.read(gate_read_descriptor, 1)
finally:
    os.close(gate_read_descriptor)
if received_gate_signal != {BARRIER_EXECUTION_SIGNAL!r}:
    sys.exit(125)
os.execv(sys.argv[2], sys.argv[2:])
'''


class SandboxLaunchAttempt:
    """실패해도 소유한 Popen을 보존한다. 종료·재시작은 호출자가 결정한다."""
    def __init__(self):
        self.state = LAUNCH_STATE_UNCONFIRMED
        self.reason = LAUNCH_NOT_STARTED
        self.process = None
        self.process_record = None
        self.identity = None

    def close_identity(self):
        if self.identity is not None:
            self.identity.close()
            self.identity = None


def _valid_file_descriptor(file_descriptor_value) -> bool:
    return type(file_descriptor_value) is int and file_descriptor_value >= 0


def _validate_launch_arguments(command, info_read_fd, info_write_fd, extra_fds):
    """예약 전에 격리 명령의 필수 옵션과 정보 파이프의 쓰기 끝을 대조한다."""
    if (
        not isinstance(command, list) or not command
        or not all(isinstance(argument, str) for argument in command)
        or not Path(command[0]).is_absolute()
        or Path(command[0]).name != BUBBLEWRAP_EXECUTABLE_NAME
        or not all(option in command for option in REQUIRED_ISOLATION_OPTIONS)
        or command.count(SANDBOX_INFO_OPTION) != 1
        or not _valid_file_descriptor(info_read_fd)
        or not _valid_file_descriptor(info_write_fd)
        or info_read_fd == info_write_fd
        or not isinstance(extra_fds, tuple)
        or not all(map(_valid_file_descriptor, extra_fds))
    ):
        raise ValueError('격리 기동 명령 또는 파일 디스크립터 오류')
    info_value_index = command.index(SANDBOX_INFO_OPTION) + 1
    if info_value_index >= len(command) or command[info_value_index] != str(info_write_fd):
        raise ValueError('격리 기동 명령 또는 파일 디스크립터 오류')


def _spawn_waiting_process(command, gate_read_descriptor, info_write_fd, extra_fds, launch_process_token):
    """자식은 부모가 실행 신호를 보낼 때까지 대기한다. 파이프 정리는 호출자가 맡는다."""
    barrier_launch_command = [*BARRIER_PYTHON_COMMAND, _SPAWN_BARRIER, str(gate_read_descriptor), *command]
    return subprocess.Popen(
        barrier_launch_command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        start_new_session=True, pass_fds=(gate_read_descriptor, info_write_fd, *extra_fds),
        env={EXECUTABLE_PATH_VARIABLE: BARRIER_EXECUTABLE_PATH, PROCESS_TOKEN_VARIABLE: launch_process_token},
    )


def _start_reserved_leader(current_launch_attempt, registry, launch_id, command, info_write_fd,
                           extra_fds, launch_process_token, provision) -> bool:
    """예약 후 정보 파이프 쓰기 끝을 인수한다. 리더 기록과 실행 신호 전달이 모두 끝나야 True다."""
    with ExitStack() as execution_gate_cleanup:
        with ExitStack() as inherited_pipe_cleanup:
            inherited_pipe_cleanup.callback(os.close, info_write_fd)
            try:
                gate_read_descriptor, gate_write_descriptor = os.pipe()
                execution_gate_cleanup.callback(os.close, gate_write_descriptor)
                inherited_pipe_cleanup.callback(os.close, gate_read_descriptor)
                current_launch_attempt.process = _spawn_waiting_process(
                    command, gate_read_descriptor, info_write_fd, extra_fds, launch_process_token
                )
            except OSError:
                current_launch_attempt.reason = PROCESS_SPAWN_UNCONFIRMED
                return False

        try:
            current_launch_attempt.process_record = capture_owned_hermes_process(
                current_launch_attempt.process, launch_process_token
            )
            registry.record_spawn(launch_id, current_launch_attempt.process_record)
            if os.write(gate_write_descriptor, BARRIER_EXECUTION_SIGNAL) != len(BARRIER_EXECUTION_SIGNAL):
                raise OSError('격리 기동 신호 전달 실패')
        except Exception:
            provision.close()
            current_launch_attempt.reason = SPAWN_RECORD_UNCONFIRMED
            return False
        return True


def launch_reserved_sandbox(registry, launch_id, command, info_read_fd, info_write_fd,
                            provision, listener, secret_fd, *, extra_fds=(), timeout=30, runtime_binding=None):
    """선행 예약 후 bwrap을 한 번 기동한다. 결과 불명은 자동 재시도하지 않는다.

    command와 fd·소켓은 호출자가 신뢰할 수 있는 소유 객체여야 한다. 성공은
    준비 신호와 프로세스 기록만 뜻하며 작업 접수·격리 검증은 별도다.
    예약이 성공한 뒤 info_write_fd의 소유권을 이 함수가 받는다. 예약 전에
    거절되면 모든 인자는 호출자 소유다. 생성한 프로세스는 자동 종료하지 않는다.
    """
    _validate_launch_arguments(command, info_read_fd, info_write_fd, extra_fds)
    current_launch_attempt = SandboxLaunchAttempt()
    launch_process_token = secrets.token_hex(16)
    if runtime_binding is None:
        registry.reserve(launch_id, process_token=launch_process_token)
    else:
        registry.reserve(launch_id, process_token=launch_process_token, runtime_binding=runtime_binding)

    if not _start_reserved_leader(
        current_launch_attempt, registry, launch_id, command, info_write_fd, extra_fds, launch_process_token, provision
    ):
        return current_launch_attempt

    server_identity_proof = None
    try:
        verified_process_record, server_identity_proof = handoff_started_sandbox(
            current_launch_attempt.process, info_read_fd, provision, listener, secret_fd, launch_process_token,
            timeout=timeout,
        )
        current_launch_attempt.process_record = verified_process_record
        registry.register(launch_id, verified_process_record, server_identity_proof)
        current_launch_attempt.identity = server_identity_proof
        server_identity_proof = None
        current_launch_attempt.state = LAUNCH_STATE_PREPARED
        current_launch_attempt.reason = SANDBOX_HANDOFF_VERIFIED
    except Exception:
        current_launch_attempt.reason = HANDOFF_REGISTRATION_UNCONFIRMED
    finally:
        if server_identity_proof is not None:
            server_identity_proof.close()
    return current_launch_attempt
