"""게이트웨이가 기동한 bubblewrap의 일회성 인증 핸드오프.

이 함수는 프로세스 생성·격리 마운트·종료·재시작을 수행하지 않는다.
info_fd는 해당 Popen의 --info-fd 전용 파이프여야 한다. 반환된 증거와
프로세스·RPC 리스너의 수명은 호출자가 관리한다.
"""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import select
import socket
import subprocess
import time

from workflow.domains.hermes_agent.independent_handoff_verify import send_listener_to_verified_sandbox
from workflow.domains.hermes_agent.independent_process import capture_owned_hermes_process


PROCESS_TOKEN_PATTERN = r'[0-9a-f]{32}'
MAX_HANDOFF_TIMEOUT_SECONDS = 60
MAX_SANDBOX_INFO_BYTES = 4096
SANDBOX_INFO_TERMINATOR = b'}\n'
SANDBOX_CHILD_PID_FIELD = 'child-pid'
PROCESS_STAT_PATH = '/proc/{pid}/stat'
PROCESS_NAME_TERMINATOR = ') '
PROCESS_START_TIME_INDEX = 19
SERVER_READY_SIGNAL = b'R'


def _validate_handoff_arguments(process, info_fd, provision, listener, process_token, timeout):
    if (
        not isinstance(process, subprocess.Popen)
        or type(info_fd) is not int or info_fd < 0
        or not isinstance(provision, socket.socket)
        or not isinstance(listener, socket.socket)
        or not isinstance(process_token, str)
        or re.fullmatch(PROCESS_TOKEN_PATTERN, process_token) is None
        or isinstance(timeout, bool) or not isinstance(timeout, (int, float))
        or not 0 < timeout <= MAX_HANDOFF_TIMEOUT_SECONDS
    ):
        raise ValueError('격리 핸드오프 입력 오류')


def _remaining_handoff_seconds(handoff_deadline_time: float, timeout_error_message: str) -> float:
    """앞 단계에서 사용한 시간만큼 다음 단계의 대기 시간을 줄인다."""
    remaining_wait_seconds = handoff_deadline_time - time.monotonic()
    if remaining_wait_seconds <= 0:
        raise TimeoutError(timeout_error_message)
    return remaining_wait_seconds


def _read_sandbox_init_pid(process, info_fd, handoff_deadline_time: float) -> int:
    """bubblewrap은 JSON을 여러 줄로 쓴다. 마지막 중괄호와 줄바꿈 또는 EOF까지 같은 기한을 적용한다."""
    sandbox_info_bytes = bytearray()
    while not sandbox_info_bytes.endswith(SANDBOX_INFO_TERMINATOR):
        remaining_wait_seconds = _remaining_handoff_seconds(handoff_deadline_time, '격리 프로세스 정보 시간 초과')
        if not select.select([info_fd], [], [], remaining_wait_seconds)[0]:
            raise TimeoutError('격리 프로세스 정보 시간 초과')
        next_info_chunk = os.read(info_fd, MAX_SANDBOX_INFO_BYTES + 1 - len(sandbox_info_bytes))
        if not next_info_chunk:
            break
        sandbox_info_bytes.extend(next_info_chunk)
        if len(sandbox_info_bytes) > MAX_SANDBOX_INFO_BYTES:
            raise ValueError('격리 프로세스 정보 크기 초과')

    sandbox_info_record = json.loads(sandbox_info_bytes)
    sandbox_init_pid = sandbox_info_record.get(SANDBOX_CHILD_PID_FIELD) if isinstance(sandbox_info_record, dict) else None
    if type(sandbox_init_pid) is not int or sandbox_init_pid <= 1 or process.poll() is not None:
        raise ValueError('격리 프로세스 정보를 확인할 수 없습니다.')
    return sandbox_init_pid


def _read_init_start_token(sandbox_init_pid: int) -> str:
    """프로세스 이름에 괄호가 포함될 수 있어 마지막 닫는 괄호 뒤에서 시작 시각을 찾는다."""
    process_stat_text = Path(PROCESS_STAT_PATH.format(pid=sandbox_init_pid)).read_text()
    process_stat_fields = process_stat_text.rpartition(PROCESS_NAME_TERMINATOR)[2].split()
    return process_stat_fields[PROCESS_START_TIME_INDEX]


def _confirm_server_readiness(handoff_connection_socket, server_identity_proof, handoff_deadline_time):
    handoff_connection_socket.settimeout(_remaining_handoff_seconds(handoff_deadline_time, 'Hermes 준비 시간 초과'))
    if handoff_connection_socket.recv(1) != SERVER_READY_SIGNAL or not server_identity_proof.alive():
        raise ValueError('Hermes 준비를 확인할 수 없습니다.')


def handoff_started_sandbox(process, info_fd, provision, listener, secret_fd, process_token, *, timeout=30):
    """검증된 상대에게 리스너와 비밀을 한 번 전달하고 프로세스 기록과 신원 증명을 반환한다.

    입력 검증 후 provision을 인수한다. info_fd, listener, secret_fd는 호출자 소유다.
    실패하거나 시간이 초과되면 결과는 미확인 상태이며 자동 종료나 재전송은 하지 않는다.
    성공 시 호출자가 반환된 신원 증명을 닫는다.
    """
    _validate_handoff_arguments(process, info_fd, provision, listener, process_token, timeout)
    handoff_deadline_time = time.monotonic() + timeout
    with ExitStack() as pending_identity_cleanup:
        with ExitStack() as temporary_handoff_resources:
            temporary_handoff_resources.callback(provision.close)
            sandbox_init_pid = _read_sandbox_init_pid(process, info_fd, handoff_deadline_time)
            init_process_descriptor = os.pidfd_open(sandbox_init_pid)
            temporary_handoff_resources.callback(os.close, init_process_descriptor)
            init_start_token = _read_init_start_token(sandbox_init_pid)
            leader_process_record = capture_owned_hermes_process(process, process_token)

            provision.settimeout(_remaining_handoff_seconds(handoff_deadline_time, '격리 핸드오프 시간 초과'))
            with provision.accept()[0] as handoff_connection_socket:
                server_identity_proof = send_listener_to_verified_sandbox(
                    handoff_connection_socket, listener, leader_process_record,
                    init_process_descriptor, sandbox_init_pid, init_start_token, secret_fd=secret_fd,
                )
                pending_identity_cleanup.callback(server_identity_proof.close)
                _confirm_server_readiness(handoff_connection_socket, server_identity_proof, handoff_deadline_time)

        pending_identity_cleanup.pop_all()
        return leader_process_record, server_identity_proof
