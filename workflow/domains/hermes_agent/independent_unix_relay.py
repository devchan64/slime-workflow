"""전달받은 Unix 리스너를 격리 네임스페이스의 루프백 서버에 연결한다."""
import select
import socket
import threading
import time


def _relay_connection(client, port, stop, idle_timeout):
    try:
        with client, socket.create_connection(('127.0.0.1', port), timeout=3) as upstream:
            client.settimeout(1)
            upstream.settimeout(1)
            peers = {client: upstream, upstream: client}
            readers = [client, upstream]
            last_activity = time.monotonic()
            while readers and not stop.is_set():
                if time.monotonic() - last_activity >= idle_timeout:
                    return
                ready, _, _ = select.select(readers, [], [], 0.2)
                for source in ready:
                    data = source.recv(65536)
                    if data:
                        peers[source].sendall(data)
                        last_activity = time.monotonic()
                    else:
                        readers.remove(source)
                        try:
                            peers[source].shutdown(socket.SHUT_WR)
                        except OSError:
                            pass
    except OSError:
        return


def serve_unix_to_loopback(listener, port, stop, *, max_connections=16, idle_timeout=3600):
    """리스너 연결을 고정 127.0.0.1 포트로만 중계한다.

    인증·서버 PID·리스너 소유권과 네임스페이스 격리는 호출자가 보장한다.
    종료 후 연결 스레드가 남으면 오류를 반환하며 종료 완료로 취급하지 않는다.
    """
    if (listener.family != socket.AF_UNIX or listener.getsockopt(socket.SOL_SOCKET, socket.SO_TYPE) != socket.SOCK_STREAM
            or listener.getsockopt(socket.SOL_SOCKET, socket.SO_ACCEPTCONN) != 1):
        raise ValueError('Unix 스트림 리스너가 필요합니다.')
    if (type(port) is not int or not 1 <= port <= 65535 or type(max_connections) is not int
            or not 1 <= max_connections <= 128 or isinstance(idle_timeout, bool)
            or not isinstance(idle_timeout, (int, float)) or not 0 < idle_timeout <= 3600
            or not isinstance(stop, threading.Event)):
        raise ValueError('중계 대상 또는 제한 오류')
    slots = threading.BoundedSemaphore(max_connections)
    workers = set()
    lock = threading.Lock()

    def run_connection(client):
        try:
            _relay_connection(client, port, stop, idle_timeout)
        finally:
            slots.release()
            with lock:
                workers.discard(threading.current_thread())

    listener.settimeout(0.2)
    try:
        while not stop.is_set():
            try:
                client, _ = listener.accept()
            except socket.timeout:
                continue
            except OSError:
                if stop.is_set():
                    break
                raise
            if not slots.acquire(blocking=False):
                client.close()
                continue
            thread = threading.Thread(target=run_connection, args=(client,), daemon=True)
            with lock:
                workers.add(thread)
            try:
                thread.start()
            except BaseException:
                with lock:
                    workers.discard(thread)
                slots.release()
                client.close()
                raise
    finally:
        stop.set()
        deadline = time.monotonic() + 5
        with lock:
            pending = list(workers)
        for thread in pending:
            thread.join(timeout=max(0, deadline - time.monotonic()))
        if any(thread.is_alive() for thread in pending):
            raise RuntimeError('Unix 중계 연결의 종료를 확인할 수 없습니다.')
