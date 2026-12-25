"""전달받은 Unix 리스너를 격리 네임스페이스의 루프백 서버에 연결한다."""
import select
import socket
import threading
import time

RELAY_LOOPBACK_ADDRESS = '127.0.0.1'
MAX_LOOPBACK_PORT = 65535
MAX_RELAY_CONNECTIONS = 128
MAX_IDLE_SECONDS = 3600
CONNECT_TIMEOUT_SECONDS = 3
TRANSFER_TIMEOUT_SECONDS = 1
RELAY_POLL_SECONDS = 0.2
WORKER_SHUTDOWN_SECONDS = 5
RELAY_CHUNK_BYTES = 65536


def _validate_relay_settings(
    unix_listener_socket, loopback_server_port, relay_stop_event, connection_slot_limit, idle_timeout_seconds
):
    if (
        unix_listener_socket.family != socket.AF_UNIX
        or unix_listener_socket.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
        or unix_listener_socket.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1
    ):
        raise ValueError('Unix 스트림 리스너가 필요합니다.')
    if (
        type(loopback_server_port) is not int or not 1 <= loopback_server_port <= MAX_LOOPBACK_PORT
        or type(connection_slot_limit) is not int or not 1 <= connection_slot_limit <= MAX_RELAY_CONNECTIONS
        or isinstance(idle_timeout_seconds, bool) or not isinstance(idle_timeout_seconds, (int, float))
        or not 0 < idle_timeout_seconds <= MAX_IDLE_SECONDS
        or not isinstance(relay_stop_event, threading.Event)
    ):
        raise ValueError('중계 대상 또는 제한 오류')


def _forward_relay_streams(unix_client_socket, upstream_relay_socket, relay_stop_event, idle_timeout_seconds):
    """한쪽에서 EOF를 받아도 반대 방향의 응답은 계속 전달한다."""
    relay_destinations = {unix_client_socket: upstream_relay_socket, upstream_relay_socket: unix_client_socket}
    active_read_sockets = list(relay_destinations)
    last_transfer_time = time.monotonic()
    while active_read_sockets and not relay_stop_event.is_set():
        if time.monotonic() - last_transfer_time >= idle_timeout_seconds:
            return
        readable_relay_sockets, _, _ = select.select(active_read_sockets, [], [], RELAY_POLL_SECONDS)
        for source_relay_socket in readable_relay_sockets:
            destination_relay_socket = relay_destinations[source_relay_socket]
            received_relay_bytes = source_relay_socket.recv(RELAY_CHUNK_BYTES)
            if received_relay_bytes:
                destination_relay_socket.sendall(received_relay_bytes)
                last_transfer_time = time.monotonic()
                continue
            active_read_sockets.remove(source_relay_socket)
            try:
                destination_relay_socket.shutdown(socket.SHUT_WR)
            except OSError:
                pass


def _relay_connection(unix_client_socket, loopback_server_port, relay_stop_event, idle_timeout_seconds):
    """연결 실패나 전송 오류는 해당 연결만 닫고 다른 연결은 유지한다."""
    try:
        with unix_client_socket, socket.create_connection(
            (RELAY_LOOPBACK_ADDRESS, loopback_server_port), timeout=CONNECT_TIMEOUT_SECONDS
        ) as upstream_relay_socket:
            unix_client_socket.settimeout(TRANSFER_TIMEOUT_SECONDS)
            upstream_relay_socket.settimeout(TRANSFER_TIMEOUT_SECONDS)
            _forward_relay_streams(unix_client_socket, upstream_relay_socket, relay_stop_event, idle_timeout_seconds)
    except OSError:
        return


class _RelayConnectionWorkers:
    """한 리스너의 동시 연결 수를 제한하고 종료할 때 남은 스레드를 확인한다."""

    def __init__(self, loopback_server_port, relay_stop_event, connection_slot_limit, idle_timeout_seconds):
        self.loopback_server_port = loopback_server_port
        self.relay_stop_event = relay_stop_event
        self.idle_timeout_seconds = idle_timeout_seconds
        self.available_connection_slots = threading.BoundedSemaphore(connection_slot_limit)
        self.active_worker_threads = set()
        self.worker_registry_lock = threading.Lock()

    def start_relay_connection(self, accepted_client_socket):
        """슬롯이 없거나 스레드를 시작하지 못하면 여기서 소켓을 닫는다."""
        if not self.available_connection_slots.acquire(blocking=False):
            accepted_client_socket.close()
            return
        relay_worker_thread = None
        try:
            relay_worker_thread = threading.Thread(
                target=self._run_relay_connection, args=(accepted_client_socket,), daemon=True
            )
            with self.worker_registry_lock:
                self.active_worker_threads.add(relay_worker_thread)
            relay_worker_thread.start()
        except BaseException:
            with self.worker_registry_lock:
                self.active_worker_threads.discard(relay_worker_thread)
            self.available_connection_slots.release()
            accepted_client_socket.close()
            raise

    def _run_relay_connection(self, accepted_client_socket):
        try:
            _relay_connection(
                accepted_client_socket, self.loopback_server_port, self.relay_stop_event, self.idle_timeout_seconds
            )
        finally:
            self.available_connection_slots.release()
            with self.worker_registry_lock:
                self.active_worker_threads.discard(threading.current_thread())

    def stop_and_wait(self):
        """모든 연결에 같은 종료 기한을 적용한다. 작업 스레드가 잠금을 얻어야 종료할 수 있다."""
        self.relay_stop_event.set()
        shutdown_deadline_time = time.monotonic() + WORKER_SHUTDOWN_SECONDS
        with self.worker_registry_lock:
            pending_worker_threads = list(self.active_worker_threads)
        for relay_worker_thread in pending_worker_threads:
            relay_worker_thread.join(timeout=max(0, shutdown_deadline_time - time.monotonic()))
        if any(relay_worker_thread.is_alive() for relay_worker_thread in pending_worker_threads):
            raise RuntimeError('Unix 중계 연결의 종료를 확인할 수 없습니다.')


def serve_unix_to_loopback(listener, port, stop, *, max_connections=16, idle_timeout=MAX_IDLE_SECONDS):
    """리스너 연결을 고정 127.0.0.1 포트로만 중계한다.

    인증·서버 PID·리스너 소유권과 네임스페이스 격리는 호출자가 보장한다.
    종료 후 연결 스레드가 남으면 오류를 반환하며 종료 완료로 취급하지 않는다.
    """
    _validate_relay_settings(listener, port, stop, max_connections, idle_timeout)
    relay_connection_workers = _RelayConnectionWorkers(port, stop, max_connections, idle_timeout)
    listener.settimeout(RELAY_POLL_SECONDS)
    try:
        while not stop.is_set():
            try:
                accepted_client_socket, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                if stop.is_set():
                    break
                raise
            relay_connection_workers.start_relay_connection(accepted_client_socket)
    finally:
        relay_connection_workers.stop_and_wait()
