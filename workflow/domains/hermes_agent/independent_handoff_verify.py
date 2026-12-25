"""일회성 리스너 전달 전 커널 peer pidfd와 소유 프로세스 신원을 확인한다."""
from contextlib import ExitStack
import os
import hashlib
import re
from pathlib import Path
import select
import socket
import struct

from workflow.domains.hermes_agent.independent_fd_handoff import send_listener_and_secret
from workflow.domains.hermes_agent.independent_process import open_owned_hermes_process

_SO_PEERPIDFD = 77  # Linux uapi; 지원하지 않는 커널은 실패 처리한다.


PEER_CREDENTIAL_FORMAT = struct.Struct('3i')
PROCESS_STAT_PATH = '/proc/{pid}/stat'
PROCESS_NAMESPACE_PATH = '/proc/{pid}/ns/pid'
PROCESS_NAME_TERMINATOR = ') '
PROCESS_EXIT_STATES = ('Z', 'X')
# 이름 뒤의 상태 필드를 0번으로 읽으면 stat의 22번째 필드가 19번이다.
PROCESS_START_TIME_INDEX = 19
RECOVERY_RECORD_FIELDS = {'init_pid', 'init_start', 'server_pid', 'server_start', 'namespace', 'binding'}
IDENTITY_BINDING_PATTERN = r'[0-9a-f]{64}'


def _read_process_fields(process_id_value: int) -> list[str]:
    process_stat_text = Path(PROCESS_STAT_PATH.format(pid=process_id_value)).read_text()
    return process_stat_text.rpartition(PROCESS_NAME_TERMINATOR)[2].split()


def _matches_sandbox_tree(init_process_fields, peer_process_fields, leader_pid, init_pid, init_start_token) -> bool:
    """리더가 init의 부모이고 init이 서버의 부모이며 세 프로세스가 같은 그룹인지 확인한다."""
    return (
        init_process_fields[0] not in PROCESS_EXIT_STATES
        and peer_process_fields[0] not in PROCESS_EXIT_STATES
        and init_process_fields[PROCESS_START_TIME_INDEX] == init_start_token
        and int(init_process_fields[1]) == leader_pid
        and int(init_process_fields[2]) == leader_pid
        and int(peer_process_fields[1]) == init_pid
        and int(peer_process_fields[2]) == leader_pid
    )


def _valid_start_token(process_start_token) -> bool:
    return isinstance(process_start_token, str) and process_start_token.isascii() and process_start_token.isdigit()


def _valid_sandbox_pid(sandbox_process_id) -> bool:
    return type(sandbox_process_id) is int and sandbox_process_id > 1


def _valid_recovery_record(recovery_record) -> bool:
    return (
        isinstance(recovery_record, dict)
        and set(recovery_record) == RECOVERY_RECORD_FIELDS
        and _valid_sandbox_pid(recovery_record['init_pid'])
        and _valid_sandbox_pid(recovery_record['server_pid'])
        and _valid_start_token(recovery_record['init_start'])
        and _valid_start_token(recovery_record['server_start'])
        and isinstance(recovery_record['namespace'], str)
        and isinstance(recovery_record['binding'], str)
        and re.fullmatch(IDENTITY_BINDING_PATTERN, recovery_record['binding']) is not None
    )


def _pidfd_pid(descriptor):
    lines = Path(f'/proc/self/fdinfo/{descriptor}').read_text().splitlines()
    matches = [line.split(':', 1)[1].strip() for line in lines if line.startswith('Pid:')]
    return int(matches[0]) if len(matches) == 1 else -1


class SandboxServerIdentity:
    """핸드오프 상대의 pidfd와 PID 네임스페이스를 보유하는 일시적 증거.

    서버가 핸드오프 상대와 같은 프로세스에서 실행되는 경우에만 사용한다.
    서버 코드나 중계 대상의 무결성은 이 객체가 보증하지 않는다.
    """
    def __init__(self, leader_fd, init_fd, peer_fd, peer_pid, init_pid, leader_pid):
        self._fds = []
        try:
            for fd in (leader_fd, init_fd, peer_fd):
                self._fds.append(os.dup(fd))
            self._peer_pid, self._init_pid, self._leader_pid = peer_pid, init_pid, leader_pid
            self._namespace = os.readlink(PROCESS_NAMESPACE_PATH.format(pid=init_pid))
            self._init_start = _read_process_fields(init_pid)[PROCESS_START_TIME_INDEX]
            self._peer_start = _read_process_fields(peer_pid)[PROCESS_START_TIME_INDEX]
            init_status = Path(f'/proc/{init_pid}/status').read_text().splitlines()
            init_matches = [line.split(':', 1)[1].split() for line in init_status if line.startswith('NSpid:')]
            status = Path(f'/proc/{peer_pid}/status').read_text().splitlines()
            matches = [line.split(':', 1)[1].split() for line in status if line.startswith('NSpid:')]
            if (len(init_matches) != 1 or len(init_matches[0]) < 2
                    or any(not item.isascii() or not item.isdigit() for item in init_matches[0])
                    or int(init_matches[0][0]) != init_pid or int(init_matches[0][-1]) != 1
                    or len(matches) != 1 or len(matches[0]) != len(init_matches[0])
                    or any(not item.isascii() or not item.isdigit() for item in matches[0])
                    or int(matches[0][0]) != peer_pid):
                raise ValueError('격리 PID 대응을 확인할 수 없습니다.')
            self._inner_pid = int(matches[0][-1])
            if self._inner_pid <= 1 or not self.alive():
                raise ValueError('격리 서버 신원을 확인할 수 없습니다.')
        except BaseException:
            self.close()
            raise

    def alive(self):
        """이미 닫혔거나 커널 신원을 다시 확인할 수 없으면 False를 반환한다."""
        try:
            leader_process_descriptor, init_process_descriptor, peer_process_descriptor = self._fds
            init_process_fields = _read_process_fields(self._init_pid)
            peer_process_fields = _read_process_fields(self._peer_pid)
            return (
                not select.select(self._fds, [], [], 0)[0]
                and _pidfd_pid(leader_process_descriptor) == self._leader_pid
                and _pidfd_pid(init_process_descriptor) == self._init_pid
                and _pidfd_pid(peer_process_descriptor) == self._peer_pid
                and _matches_sandbox_tree(
                    init_process_fields, peer_process_fields, self._leader_pid, self._init_pid, self._init_start
                )
                and peer_process_fields[PROCESS_START_TIME_INDEX] == self._peer_start
                and os.readlink(PROCESS_NAMESPACE_PATH.format(pid=self._init_pid)) == self._namespace
                and os.readlink(PROCESS_NAMESPACE_PATH.format(pid=self._peer_pid)) == self._namespace
            )
        except (OSError, ValueError, IndexError):
            return False

    def matches(self, identity, leader_pid):
        return (leader_pid == self._leader_pid and self.alive() and isinstance(identity, dict)
                and identity.get('ok') is True and type(identity.get('pid')) is int
                and identity['pid'] == self._inner_pid and identity.get('role') == 'serve'
                and identity.get('servesSpa') is False)

    def open_server_pidfd(self, leader_pid):
        """같은 리더에 속한 살아 있는 핸드오프 상대의 pidfd를 복제한다."""
        if leader_pid != self._leader_pid or not self.alive():
            raise ValueError('격리 서버 신원을 확인할 수 없습니다.')
        return os.dup(self._fds[2])

    def binding(self):
        """호출자가 리더의 부팅 신원과 함께 저장할 상대 식별 해시."""
        if not self.alive():
            raise ValueError('격리 서버 신원을 확인할 수 없습니다.')
        return self._binding_value()

    def _binding_value(self):
        raw = f'{self._leader_pid}:{self._init_pid}:{self._peer_pid}:{self._peer_start}:{self._namespace}'
        return hashlib.sha256(raw.encode('ascii')).hexdigest()

    def exited_binding(self):
        """세 pidfd의 종료가 모두 관측될 때만 당시 신원 해시를 반환한다."""
        observed = self.observe_exit()
        if any(observed[key] != 'exited' for key in ('leader', 'namespace_init', 'server')):
            raise ValueError('격리 프로세스 전체의 종료를 확인할 수 없습니다.')
        return self._binding_value()

    def observe_exit(self):
        """보유한 pidfd에서 네임스페이스 init·서버·리더 종료를 관측한다.

        init이 PID 1인 네임스페이스는 init 종료 시 커널이 내부 작업을 정리한다.
        호스트에 위임된 프로세스·GPU 예약·저장 결과는 이 관측에 포함되지 않는다.
        """
        unknown = {'namespace_init': 'unconfirmed', 'server': 'unconfirmed',
                   'leader': 'unconfirmed', 'external_cleanup_verified': False}
        try:
            leader_fd, init_fd, peer_fd = self._fds
            ready = set(select.select(self._fds, [], [], 0)[0])
            return {'namespace_init': 'exited' if init_fd in ready else 'running',
                    'server': 'exited' if peer_fd in ready else 'running',
                    'leader': 'exited' if leader_fd in ready else 'running',
                    'external_cleanup_verified': False}
        except (OSError, ValueError):
            return unknown

    def recovery_record(self):
        """신뢰된 운영 저장소에 보관할 커널 신원. 인증값과 pidfd는 포함하지 않는다."""
        return {'init_pid': self._init_pid, 'init_start': self._init_start,
                'server_pid': self._peer_pid, 'server_start': self._peer_start,
                'namespace': self._namespace, 'binding': self.binding()}

    def close(self):
        while self._fds:
            os.close(self._fds.pop())


def recover_sandbox_identity(process_record, recovery_record):
    """같은 부팅과 PID 네임스페이스의 살아 있는 신원을 다시 연다.

    두 기록은 검증된 핸드오프에서 만들어 신뢰된 저장소에 보관해야 한다.
    이 함수는 서버 코드·소켓·세션·GPU 작업의 소유권을 복구하지 않는다.
    확인 불가나 프로세스 소멸은 None이며 재시작 허가가 아니다.
    """
    if not _valid_recovery_record(recovery_record):
        return None
    leader_process_descriptor = open_owned_hermes_process(process_record)
    if leader_process_descriptor is None:
        return None
    sandbox_init_pid = recovery_record['init_pid']
    sandbox_server_pid = recovery_record['server_pid']
    with ExitStack() as temporary_process_descriptors:
        temporary_process_descriptors.callback(os.close, leader_process_descriptor)
        try:
            init_process_descriptor = os.pidfd_open(sandbox_init_pid)
            temporary_process_descriptors.callback(os.close, init_process_descriptor)
            server_process_descriptor = os.pidfd_open(sandbox_server_pid)
            temporary_process_descriptors.callback(os.close, server_process_descriptor)
            server_identity_proof = SandboxServerIdentity(
                leader_process_descriptor, init_process_descriptor, server_process_descriptor,
                sandbox_server_pid, sandbox_init_pid, process_record['worker_pgid'],
            )
            with ExitStack() as unverified_identity_cleanup:
                unverified_identity_cleanup.callback(server_identity_proof.close)
                if server_identity_proof.recovery_record() != recovery_record:
                    return None
                unverified_identity_cleanup.pop_all()
                return server_identity_proof
        except (OSError, ValueError, IndexError, KeyError, OverflowError):
            return None


def send_listener_to_verified_sandbox(connection, listener, process_record, init_fd, init_pid, init_start_token, *, secret_fd):
    """bwrap이 보고한 PID 네임스페이스 init의 직접 자식에만 전달한다.

    init_fd는 호출자가 bwrap의 신뢰 가능한 info-fd 결과를 읽은 직후 열고
    전달까지 보유해야 한다. 리스너·봉인 인증값과 일회성 연결은 호출자가 관리한다.
    성공 시 반환한 서버 신원은 호출자가 닫아야 한다.
    """
    if type(init_fd) is not int or not _valid_sandbox_pid(init_pid) or not _valid_start_token(init_start_token):
        raise ValueError('격리 초기 프로세스 신원 형식 오류')
    leader_process_descriptor = open_owned_hermes_process(process_record)
    if leader_process_descriptor is None:
        raise ValueError('관리 프로세스 신원을 확인할 수 없습니다.')
    with ExitStack() as temporary_process_descriptors:
        temporary_process_descriptors.callback(os.close, leader_process_descriptor)
        try:
            peer_credential_bytes = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, PEER_CREDENTIAL_FORMAT.size)
            peer_process_id, peer_user_id, _peer_group_id = PEER_CREDENTIAL_FORMAT.unpack(peer_credential_bytes)
            peer_process_descriptor = connection.getsockopt(socket.SOL_SOCKET, _SO_PEERPIDFD)
            temporary_process_descriptors.callback(os.close, peer_process_descriptor)
            os.set_inheritable(peer_process_descriptor, False)
            init_process_fields = _read_process_fields(init_pid)
            peer_process_fields = _read_process_fields(peer_process_id)
            sandbox_leader_pid = process_record['worker_pgid']
            if (
                peer_process_id <= 1 or peer_user_id != os.geteuid()
                or _pidfd_pid(peer_process_descriptor) != peer_process_id
                or _pidfd_pid(init_fd) != init_pid
                or not _matches_sandbox_tree(
                    init_process_fields, peer_process_fields, sandbox_leader_pid, init_pid, init_start_token
                )
                or select.select([peer_process_descriptor, init_fd, leader_process_descriptor], [], [], 0)[0]
            ):
                raise ValueError('격리 프로세스와 핸드오프 상대가 일치하지 않습니다.')
            server_identity_proof = SandboxServerIdentity(
                leader_process_descriptor, init_fd, peer_process_descriptor, peer_process_id, init_pid, sandbox_leader_pid
            )
            try:
                send_listener_and_secret(connection, listener, secret_fd)
            except BaseException:
                server_identity_proof.close()
                raise
            return server_identity_proof
        except (OSError, IndexError, KeyError, struct.error):
            raise ValueError('핸드오프 상대의 신원을 확인할 수 없습니다.') from None
