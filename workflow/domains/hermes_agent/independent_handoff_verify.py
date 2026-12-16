"""일회성 리스너 전달 전 커널 peer pidfd와 소유 프로세스 신원을 확인한다."""
import os
import hashlib
import re
from pathlib import Path
import select
import socket
import struct

from workflow.domains.hermes_agent.independent_fd_handoff import send_listener, send_listener_and_secret
from workflow.domains.hermes_agent.independent_process import open_owned_hermes_process

_SO_PEERPIDFD = 77  # Linux uapi; 지원하지 않는 커널은 실패 처리한다.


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
            self._namespace = os.readlink(f'/proc/{init_pid}/ns/pid')
            self._init_start = Path(f'/proc/{init_pid}/stat').read_text().rpartition(') ')[2].split()[19]
            self._peer_start = Path(f'/proc/{peer_pid}/stat').read_text().rpartition(') ')[2].split()[19]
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
        try:
            leader_fd, init_fd, peer_fd = self._fds
            init = Path(f'/proc/{self._init_pid}/stat').read_text().rpartition(') ')[2].split()
            peer = Path(f'/proc/{self._peer_pid}/stat').read_text().rpartition(') ')[2].split()
            return (not select.select(self._fds, [], [], 0)[0]
                    and _pidfd_pid(leader_fd) == self._leader_pid
                    and _pidfd_pid(init_fd) == self._init_pid and _pidfd_pid(peer_fd) == self._peer_pid
                    and init[0] not in ('Z', 'X') and peer[0] not in ('Z', 'X')
                    and int(init[1]) == self._leader_pid and int(init[2]) == self._leader_pid
                    and init[19] == self._init_start
                    and int(peer[1]) == self._init_pid and int(peer[2]) == self._leader_pid
                    and peer[19] == self._peer_start
                    and os.readlink(f'/proc/{self._init_pid}/ns/pid') == self._namespace
                    and os.readlink(f'/proc/{self._peer_pid}/ns/pid') == self._namespace)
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
    fields = {'init_pid', 'init_start', 'server_pid', 'server_start', 'namespace', 'binding'}
    if not isinstance(recovery_record, dict) or set(recovery_record) != fields:
        return None
    init_pid, server_pid = recovery_record['init_pid'], recovery_record['server_pid']
    if (type(init_pid) is not int or init_pid <= 1 or type(server_pid) is not int or server_pid <= 1
            or any(not isinstance(recovery_record[key], str) or not recovery_record[key].isascii()
                   or not recovery_record[key].isdigit() for key in ('init_start', 'server_start'))
            or not isinstance(recovery_record['namespace'], str)
            or not isinstance(recovery_record['binding'], str)
            or re.fullmatch(r'[0-9a-f]{64}', recovery_record['binding']) is None):
        return None
    leader_fd = open_owned_hermes_process(process_record)
    if leader_fd is None:
        return None
    init_fd = peer_fd = None
    proof = None
    try:
        init_fd = os.pidfd_open(init_pid)
        peer_fd = os.pidfd_open(server_pid)
        proof = SandboxServerIdentity(leader_fd, init_fd, peer_fd, server_pid, init_pid, process_record['worker_pgid'])
        if proof.recovery_record() != recovery_record:
            return None
        result, proof = proof, None
        return result
    except (OSError, ValueError, IndexError, KeyError):
        return None
    finally:
        if proof is not None:
            proof.close()
        if peer_fd is not None:
            os.close(peer_fd)
        if init_fd is not None:
            os.close(init_fd)
        os.close(leader_fd)


def send_listener_to_verified_sandbox(connection, listener, process_record, init_fd, init_pid, init_start_token, *, secret_fd=None, capture_identity=False):
    """bwrap이 보고한 PID 네임스페이스 init의 직접 자식에만 전달한다.

    init_fd는 호출자가 bwrap의 신뢰 가능한 info-fd 결과를 읽은 직후 열고
    전달까지 보유해야 한다. 리스너와 일회성 연결의 수명은 호출자가 관리한다.
    """
    if (type(init_fd) is not int or type(init_pid) is not int or init_pid <= 1
            or not isinstance(init_start_token, str) or not init_start_token.isascii()
            or not init_start_token.isdigit()):
        raise ValueError('격리 초기 프로세스 신원 형식 오류')
    leader_fd = open_owned_hermes_process(process_record)
    if leader_fd is None:
        raise ValueError('관리 프로세스 신원을 확인할 수 없습니다.')
    peer_fd = None
    try:
        pid, uid, _gid = struct.unpack('3i', connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i')))
        peer_fd = connection.getsockopt(socket.SOL_SOCKET, _SO_PEERPIDFD)
        os.set_inheritable(peer_fd, False)
        init = Path(f'/proc/{init_pid}/stat').read_text().rpartition(') ')[2].split()
        peer = Path(f'/proc/{pid}/stat').read_text().rpartition(') ')[2].split()
        leader = process_record['worker_pgid']
        if (pid <= 1 or uid != os.geteuid() or _pidfd_pid(peer_fd) != pid or _pidfd_pid(init_fd) != init_pid
                or init[0] in ('Z', 'X') or peer[0] in ('Z', 'X') or init[19] != init_start_token
                or int(init[1]) != leader or int(init[2]) != leader
                or int(peer[1]) != init_pid or int(peer[2]) != leader
                or select.select([peer_fd, init_fd, leader_fd], [], [], 0)[0]):
            raise ValueError('격리 프로세스와 핸드오프 상대가 일치하지 않습니다.')
        proof = SandboxServerIdentity(leader_fd, init_fd, peer_fd, pid, init_pid, leader) if capture_identity else None
        try:
            if secret_fd is None:
                send_listener(connection, listener)
            else:
                send_listener_and_secret(connection, listener, secret_fd)
        except BaseException:
            if proof is not None:
                proof.close()
            raise
        return proof
    except (OSError, IndexError, KeyError, struct.error):
        raise ValueError('핸드오프 상대의 신원을 확인할 수 없습니다.') from None
    finally:
        if peer_fd is not None:
            os.close(peer_fd)
        os.close(leader_fd)


def send_listener_to_verified_peer(connection, listener, process_record, peer_pid, peer_start_token):
    """신뢰할 수 있는 bwrap child-pid와 그 시작 시각을 받은 경우에만 전송한다.

    child-pid의 출처와 일회성 수신 시점은 호출자가 보장해야 한다. 이 함수는
    자식의 실행 코드·격리·서버 수명을 증명하지 않는다.
    """
    if (type(peer_pid) is not int or peer_pid <= 1 or not isinstance(peer_start_token, str)
            or not peer_start_token.isascii() or not peer_start_token.isdigit()):
        raise ValueError('핸드오프 대상 신원 형식 오류')
    leader_fd = open_owned_hermes_process(process_record)
    if leader_fd is None:
        raise ValueError('관리 프로세스 신원을 확인할 수 없습니다.')
    peer_fd = None
    try:
        credentials = connection.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize('3i'))
        pid, uid, _gid = struct.unpack('3i', credentials)
        peer_fd = connection.getsockopt(socket.SOL_SOCKET, _SO_PEERPIDFD)
        os.set_inheritable(peer_fd, False)
        fields = Path(f'/proc/{peer_pid}/stat').read_text().rpartition(') ')[2].split()
        info = Path(f'/proc/self/fdinfo/{peer_fd}').read_text().splitlines()
        pid_lines = [line.split(':', 1)[1].strip() for line in info if line.startswith('Pid:')]
        if (pid != peer_pid or uid != os.geteuid() or pid_lines != [str(peer_pid)]
                or fields[0] in ('Z', 'X') or fields[19] != peer_start_token
                or int(fields[2]) != process_record['worker_pgid']
                or select.select([peer_fd, leader_fd], [], [], 0)[0]):
            raise ValueError('핸드오프 상대의 신원이 일치하지 않습니다.')
        send_listener(connection, listener)
    except (OSError, IndexError, KeyError, struct.error):
        raise ValueError('핸드오프 상대의 신원을 확인할 수 없습니다.') from None
    finally:
        if peer_fd is not None:
            os.close(peer_fd)
        os.close(leader_fd)
