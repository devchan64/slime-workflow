"""예약·프로세스 생성·검증된 핸드오프를 결합하는 비활성 기동 구성 요소.

호출자는 고정 소스와 실행 환경, 명령의 전체 마운트·네트워크·설정 경계를
검증해야 한다. 이 구성 요소는 운영 게이트웨이에 연결하지 않는다.
"""
import os
from pathlib import Path
import secrets
import subprocess

from workflow.domains.hermes_agent.independent_sandbox_handoff import handoff_started_sandbox
from workflow.domains.hermes_agent.independent_process import capture_owned_hermes_process

_SPAWN_BARRIER = '''import os, sys
fd = int(sys.argv[1])
try:
    signal = os.read(fd, 1)
finally:
    os.close(fd)
if signal != b"G":
    sys.exit(125)
os.execv(sys.argv[2], sys.argv[2:])
'''


class SandboxLaunchAttempt:
    """실패해도 소유한 Popen을 보존한다. 종료·재시작은 호출자가 결정한다."""
    def __init__(self):
        self.state = 'unconfirmed'
        self.reason = 'not_started'
        self.process = None
        self.process_record = None
        self.identity = None

    def close_identity(self):
        if self.identity is not None:
            self.identity.close()
            self.identity = None


def launch_reserved_sandbox(registry, launch_id, command, info_read_fd, info_write_fd,
                            provision, listener, secret_fd, *, extra_fds=(), timeout=30, runtime_binding=None):
    """선행 예약 후 bwrap을 한 번 기동한다. 결과 불명은 자동 재시도하지 않는다.

    command와 fd·소켓은 호출자가 신뢰할 수 있는 소유 객체여야 한다. 성공은
    준비 신호와 프로세스 기록만 뜻하며 작업 접수·격리 검증은 별도다.
    예약이 성공한 뒤 info_write_fd의 소유권을 이 함수가 받는다. 예약 전에
    거절되면 모든 인자는 호출자 소유다. 생성한 프로세스는 자동 종료하지 않는다.
    """
    if (not isinstance(command, list) or not command or any(not isinstance(item, str) for item in command)
            or not Path(command[0]).is_absolute() or Path(command[0]).name != 'bwrap'
            or '--unshare-all' not in command or '--clearenv' not in command
            or command.count('--info-fd') != 1 or type(info_write_fd) is not int or info_write_fd < 0
            or type(info_read_fd) is not int or info_read_fd < 0 or info_read_fd == info_write_fd
            or command.index('--info-fd') + 1 >= len(command)
            or command[command.index('--info-fd') + 1] != str(info_write_fd)
            or not isinstance(extra_fds, tuple) or any(type(fd) is not int or fd < 0 for fd in extra_fds)):
        raise ValueError('격리 기동 명령 또는 파일 디스크립터 오류')
    result = SandboxLaunchAttempt()
    token = secrets.token_hex(16)
    if runtime_binding is None:
        registry.reserve(launch_id, process_token=token)
    else:
        registry.reserve(launch_id, process_token=token, runtime_binding=runtime_binding)
    gate_read = gate_write = None
    try:
        try:
            gate_read, gate_write = os.pipe()
            wrapper = ['/usr/bin/python3', '-I', '-B', '-c', _SPAWN_BARRIER, str(gate_read), *command]
            result.process = subprocess.Popen(wrapper, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                                              stderr=subprocess.DEVNULL, start_new_session=True,
                                              pass_fds=(gate_read, info_write_fd, *extra_fds),
                                              env={'PATH': '/usr/bin:/bin', 'SLIME_HERMES_PROCESS_TOKEN': token})
        except OSError:
            if gate_write is not None:
                os.close(gate_write)
                gate_write = None
            result.reason = 'spawn_unconfirmed'
            return result
    finally:
        if gate_read is not None:
            os.close(gate_read)
        os.close(info_write_fd)
    proof = None
    try:
        record = capture_owned_hermes_process(result.process, token)
        result.process_record = record
        registry.record_spawn(launch_id, record)
        if os.write(gate_write, b'G') != 1:
            raise OSError('격리 기동 신호 전달 실패')
    except Exception:
        provision.close()
        result.reason = 'spawn_record_unconfirmed'
        return result
    finally:
        if gate_write is not None:
            os.close(gate_write)
    try:
        record, proof = handoff_started_sandbox(result.process, info_read_fd, provision, listener, secret_fd, token,
                                                timeout=timeout)
        result.process_record = record
        registry.register(launch_id, record, proof)
        result.identity, proof = proof, None
        result.state, result.reason = 'prepared', 'handoff_verified'
        return result
    except Exception:
        result.reason = 'handoff_or_registration_unconfirmed'
        return result
    finally:
        if proof is not None:
            proof.close()
