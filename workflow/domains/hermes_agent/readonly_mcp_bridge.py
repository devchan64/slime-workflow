"""격리된 Hermes의 조회 요청만 기존 워크플로 게이트웨이로 전달한다."""
import json
import io
import errno
import fcntl
import os
from pathlib import Path
import socket
import stat
import sys
import threading
from types import SimpleNamespace
from contextlib import contextmanager

READONLY_BRIDGE_SOCKET_NAME = 'slime-readonly.sock'
MAX_REQUEST = 16384
MAX_RESPONSE = 2_000_000
_RETAINED_BRIDGE_LOCKS = []
_PENDING_BRIDGE_CLEANUPS = []
_FIELDS = {
    'hermes-service-registration': {'query', 'offset', 'limit'},
    'hermes-world-map': {'map'},
    'hermes-expression-catalog': {'query', 'offset', 'limit', 'snapshot'},
}


class _ActiveBridgeRequest(RuntimeError):
    def __init__(self, thread, directory, directory_identity, socket_identity):
        super().__init__('조회 브리지의 실행 중 요청이 종료되지 않았습니다.')
        self.thread, self.directory = thread, directory
        self.directory_identity, self.socket_identity = directory_identity, socket_identity


class ManagedBridgePending(RuntimeError):
    def __init__(self, cleanup):
        super().__init__('조회 브리지의 실행 중 요청이 종료되지 않았습니다.')
        self.cleanup = cleanup


class _PendingBridgeCleanup:
    """작업이 끝날 때까지 잠금을 보유하고 명시적 호출 시 정리를 마친다."""
    def __init__(self, active, lock_fd):
        self.active, self.lock_fd = active, lock_fd
        self.unlinked = False

    def finish(self):
        if self.lock_fd is None:
            return True
        if self.active.thread.is_alive():
            return False
        directory = self.active.directory
        descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            info = os.fstat(descriptor)
            if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
                    or stat.S_IMODE(info.st_mode) & 0o077
                    or (info.st_dev, info.st_ino) != self.active.directory_identity):
                raise ValueError('조회 브리지 디렉터리 신원이 변경되었습니다.')
            try:
                current = os.stat(READONLY_BRIDGE_SOCKET_NAME, dir_fd=descriptor, follow_symlinks=False)
            except FileNotFoundError:
                current = None
            if not self.unlinked:
                if (current is None or not stat.S_ISSOCK(current.st_mode) or current.st_uid != os.geteuid()
                        or stat.S_IMODE(current.st_mode) & 0o077
                        or (current.st_dev, current.st_ino) != self.active.socket_identity):
                    raise ValueError('조회 브리지 소켓 신원이 변경되었습니다.')
                os.unlink(READONLY_BRIDGE_SOCKET_NAME, dir_fd=descriptor)
                self.unlinked = True
            elif current is not None:
                raise ValueError('조회 브리지 소켓 경로가 다시 사용되었습니다.')
            os.fsync(descriptor)
        finally:
            os.close(descriptor)
        os.close(self.lock_fd)
        self.lock_fd = None
        _PENDING_BRIDGE_CLEANUPS.remove(self)
        return True


def gateway_readonly_dispatch(gateway_address):
    """공용 명령 게이트웨이만 호출하는 조회 전달 함수를 만든다.

    게이트웨이 수명·서버 신원·다른 요청과의 동시성은 호출자가 관리한다.
    쓰기 명령과 추가 필드는 브리지와 이 함수 양쪽에서 거절한다.
    """
    from workflow.common.management_environment import validate_gateway_address
    address = validate_gateway_address(gateway_address)

    def dispatch(command, payload):
        from workflow.common.management_gateway import execute_management_command
        if (not isinstance(command, str) or command not in _FIELDS or not isinstance(payload, dict)
                or set(payload) - _FIELDS[command]):
            raise ValueError('허용되지 않은 조회 요청')
        result = execute_management_command('hermes-agent', command, payload, address)
        if not isinstance(result, dict):
            raise ValueError('워크플로 게이트웨이 조회 응답 오류')
        return result
    return dispatch


def gateway_inprocess_readonly_dispatch(service_handlers, gateway_port):
    """게이트웨이 프로세스 안에서 같은 명령 디스패치를 사용한다.

    호출자는 실행 중인 게이트웨이의 서비스 바인딩과 실제 리스너 포트를
    전달해야 한다. TCP 포트 재연결이 없으므로 다른 프로세스로 연결되지 않는다.
    소켓 클라이언트의 권한과 브리지 수명은 별도로 관리해야 한다.
    """
    if (not isinstance(service_handlers, dict) or not callable(service_handlers.get('hermes-agent'))
            or type(gateway_port) is not int or not 1 <= gateway_port <= 65535):
        raise ValueError('워크플로 게이트웨이 서비스 바인딩 오류')
    handler = service_handlers['hermes-agent']
    origin = f'http://127.0.0.1:{gateway_port}'

    class Response:
        def __init__(self):
            self.headers = {'Host': f'127.0.0.1:{gateway_port}', 'Origin': origin}
            self.server = SimpleNamespace(server_port=gateway_port)
            self.wfile = io.BytesIO()
            self.status = None
        def send_response(self, status):
            if self.status is not None:
                raise ValueError('워크플로 게이트웨이 중복 응답')
            self.status = status
        def send_header(self, name, value):
            pass
        def end_headers(self):
            pass

    def dispatch(command, payload):
        from workflow.common.management_gateway import execute_management_command
        if (not isinstance(command, str) or command not in _FIELDS or not isinstance(payload, dict)
                or set(payload) - _FIELDS[command]):
            raise ValueError('허용되지 않은 조회 요청')
        response = Response()
        execute_management_command('hermes-agent', command, payload, gateway_request_handler=response,
                                   service_handler_values={'hermes-agent': handler})
        raw = response.wfile.getvalue()
        if response.status != 200 or len(raw) > MAX_RESPONSE:
            raise ValueError('워크플로 게이트웨이 조회 응답 오류')
        result = json.loads(raw)
        if not isinstance(result, dict):
            raise ValueError('워크플로 게이트웨이 조회 응답 오류')
        return result
    return dispatch


def handle_readonly_connection(client, dispatch):
    """dispatch는 (명령, 입력)을 기존 hermes-agent 서비스에 전달한다."""
    from workflow.common.management_gateway import parse_management_request_json
    with client:
        client.settimeout(30)
        try:
            data = b''
            while b'\n' not in data and len(data) <= MAX_REQUEST:
                chunk = client.recv(min(4096, MAX_REQUEST + 1 - len(data)))
                if not chunk:
                    break
                data += chunk
            if len(data) > MAX_REQUEST or not data.endswith(b'\n') or data.count(b'\n') != 1:
                raise ValueError('요청 크기 또는 형식 오류')
            request = parse_management_request_json(data[:-1])
            if not isinstance(request, dict) or set(request) != {'command', 'payload'}:
                raise ValueError('요청 필드 오류')
            command, payload = request['command'], request['payload']
            if not isinstance(command, str) or command not in _FIELDS or not isinstance(payload, dict) or set(payload) - _FIELDS[command]:
                raise ValueError('허용되지 않은 조회 요청')
            result = dispatch(command, payload)
            if not isinstance(result, dict):
                raise ValueError('조회 응답 오류')
            encoded = json.dumps({'result': result}, ensure_ascii=False, allow_nan=False).encode('utf-8')
            if len(encoded) > MAX_RESPONSE:
                raise ValueError('조회 응답 크기 초과')
        except (OSError, RuntimeError, ValueError, TypeError, KeyError):
            encoded = b'{"error":"readonly request failed"}'
        try:
            client.sendall(encoded + b'\n')
        except OSError:
            pass


def serve_readonly_connections(listener, dispatch, stop=None):
    while stop is None or not stop.is_set():
        try:
            client, _ = listener.accept()
        except socket.timeout:
            continue
        except OSError:
            return
        handle_readonly_connection(client, dispatch)


@contextmanager
def open_readonly_bridge(directory, dispatch):
    """접근 제한된 운영 디렉터리에 소켓을 만들고 사용 종료 후 정리한다.

    부모 경로는 호출자가 신뢰할 수 있어야 한다. 다른 파일이나 남은 소켓은
    교체하지 않으며, 실행 중인 핸들러가 끝나지 않으면 경로를 보존한다.
    """
    directory = Path(directory)
    info = directory.lstat()
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.geteuid()
            or stat.S_IMODE(info.st_mode) & 0o077 or not callable(dispatch)):
        raise ValueError('조회 브리지 운영 디렉터리 또는 전달 함수 오류')
    path = directory / READONLY_BRIDGE_SOCKET_NAME
    listener = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    thread = None
    owned = None
    stop = threading.Event()
    try:
        listener.bind(str(path))
        owned = path.lstat()
        os.chmod(path, 0o600)
        listener.listen(4)
        listener.settimeout(0.2)
        thread = threading.Thread(target=serve_readonly_connections, args=(listener, dispatch, stop), daemon=True)
        thread.start()
        yield path
    finally:
        stop.set()
        listener.close()
        if thread is not None:
            thread.join(timeout=2)
            if thread.is_alive():
                raise _ActiveBridgeRequest(thread, directory, (info.st_dev, info.st_ino),
                                           (owned.st_dev, owned.st_ino))
        if owned is not None:
            try:
                current = path.lstat()
                if (stat.S_ISSOCK(current.st_mode) and current.st_dev == owned.st_dev
                        and current.st_ino == owned.st_ino):
                    path.unlink()
            except FileNotFoundError:
                pass


@contextmanager
def open_managed_readonly_bridge(directory, dispatch, *, stale_expected=None):
    """전용 잠금 아래 기록과 일치하는 죽은 소켓만 회수한다.

    상위 경로와 같은 UID 프로세스, 이 잠금 규약을 준수하는 모든 브리지 소유자는
    신뢰되어야 한다. 확인 불가한 기존 경로는 수정하지 않는다.
    """
    directory = Path(directory)
    parent = directory.parent.lstat()
    if not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or stat.S_IMODE(parent.st_mode) & 0o077:
        raise ValueError('조회 브리지 잠금 디렉터리 오류')
    directory_info = directory.lstat()
    if (not stat.S_ISDIR(directory_info.st_mode) or directory_info.st_uid != os.geteuid()
            or stat.S_IMODE(directory_info.st_mode) & 0o077):
        raise ValueError('조회 브리지 디렉터리 오류')
    lock_path = directory.parent / '.readonly-bridge.lock'
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
                or stat.S_IMODE(info.st_mode) & 0o077 or info.st_nlink != 1):
            raise ValueError('조회 브리지 잠금 파일 오류')
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        current_lock = lock_path.lstat()
        if (current_lock.st_dev, current_lock.st_ino) != (info.st_dev, info.st_ino):
            raise ValueError('조회 브리지 잠금 파일이 변경되었습니다.')
        path = directory / READONLY_BRIDGE_SOCKET_NAME
        try:
            existing = path.lstat()
        except FileNotFoundError:
            existing = None
        if existing is not None and stale_expected is not None:
            if (not isinstance(stale_expected, dict) or set(stale_expected) != {'device', 'inode'}
                    or not stat.S_ISSOCK(existing.st_mode) or existing.st_uid != os.geteuid()
                    or stat.S_IMODE(existing.st_mode) & 0o077
                    or (existing.st_dev, existing.st_ino) != (stale_expected['device'], stale_expected['inode'])):
                raise ValueError('이전 조회 소켓 신원이 일치하지 않습니다.')
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                probe.settimeout(1)
                try:
                    probe.connect(str(path))
                except OSError as exc:
                    if exc.errno != errno.ECONNREFUSED:
                        raise ValueError('이전 조회 소켓 상태를 확인할 수 없습니다.') from None
                else:
                    raise ValueError('이전 조회 소켓이 아직 연결을 받습니다.')
            current = path.lstat()
            if (current.st_dev, current.st_ino) != (existing.st_dev, existing.st_ino):
                raise ValueError('이전 조회 소켓이 변경되었습니다.')
            path.unlink()
        bridge = open_readonly_bridge(directory, dispatch)
        result = bridge.__enter__()
        try:
            yield result
        finally:
            try:
                bridge.__exit__(*sys.exc_info())
            except _ActiveBridgeRequest as active:
                pending = _PendingBridgeCleanup(active, fd)
                _PENDING_BRIDGE_CLEANUPS.append(pending)
                fd = None
                raise ManagedBridgePending(pending) from None
            except BaseException:
                # 진행 중인 요청이 남아 있다면 프로세스 종료까지 잠금을 유지한다.
                _RETAINED_BRIDGE_LOCKS.append(fd)
                fd = None
                raise
    finally:
        if fd is not None:
            os.close(fd)
