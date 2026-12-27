"""상주 모델 작업 수명 동안 사용권을 유지하는 내부 클라이언트."""
from workflow.domains.hermes_agent.gpu_handoff_contract import RESIDENT_LEASE_SOCKET, RESIDENT_SOCKET_NAME
from workflow.domains.hermes_agent.worker_event_contract import (
    MODEL_REQUEST_END,
    MODEL_REQUEST_START,
    MODEL_RESPONSE_RECEIVED,
)
from contextlib import contextmanager
import os
from pathlib import Path
import select
import socket
import stat
import threading
import time
from datetime import datetime, timezone
from workflow.common.generation_records import write_record_atomically


def connect_resident_socket(directory, name, *, timeout=5):
    """긴 작업 경로도 상대 소켓 경로로 연결하고 심볼릭 링크는 거부한다."""
    if name not in (RESIDENT_LEASE_SOCKET, RESIDENT_SOCKET_NAME):
        raise ValueError('상주 모델 소켓 이름 오류')
    directory = Path(directory)
    descriptor = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    client = socket.socket(socket.AF_UNIX)
    try:
        metadata = os.stat(name, dir_fd=descriptor, follow_symlinks=False)
        if not stat.S_ISSOCK(metadata.st_mode):
            raise ValueError('상주 모델 소켓 형식 오류')
        client.settimeout(timeout)
        client.connect(f'/proc/self/fd/{descriptor}/{name}')
        return client
    except BaseException:
        client.close()
        raise
    finally:
        os.close(descriptor)


@contextmanager
def hold_resident_lease(directory):
    """수락된 연결이 살아 있는 동안만 해당 대화의 GPU 사용권이 유지된다."""
    with connect_resident_socket(directory, RESIDENT_LEASE_SOCKET) as client:
        response = b''
        while len(response) < 3:
            fragment = client.recv(3 - len(response))
            if not fragment:
                break
            response += fragment
        if response != b'OK\n':
            raise RuntimeError('상주 모델 사용권을 확인할 수 없습니다.')
        client.settimeout(None)
        yield


class ModelRequestObservation:
    """이 작업의 프록시 연결 상태만 기록하며 요청 내용은 보관하지 않는다."""
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()
        self.active = 0
        self.last_request = None
        self.last_response = None
        self.last_end = None

    def change(self, kind):
        """관측 파일 쓰기가 실패해도 중계는 계속하며 다음 이벤트에서 최신 상태를 기록한다."""
        with self.lock:
            now = datetime.now(timezone.utc).isoformat()
            if kind == MODEL_REQUEST_START:
                self.active += 1
                self.last_request = now
            elif kind == MODEL_RESPONSE_RECEIVED:
                self.last_response = now
            elif kind == MODEL_REQUEST_END:
                self.active = max(0, self.active - 1)
                self.last_end = now
            try:
                write_record_atomically(self.path, {
                    'active': self.active,
                    'last_request_at': self.last_request,
                    'last_response_at': self.last_response,
                    'last_end_at': self.last_end,
                })
            except OSError:
                pass


def _relay_resident_connection(client, directory, observation=None):
    started=False; last_write=0.0
    try:
        with client, connect_resident_socket(directory, RESIDENT_SOCKET_NAME, timeout=15) as server:
            server.settimeout(None)
            while True:
                readable, _, _ = select.select([client, server], [], [], 3600)
                if not readable:
                    return
                for source in readable:
                    data = source.recv(65536)
                    if not data:
                        return
                    if observation and source is client and not started:
                        observation.change(MODEL_REQUEST_START);started=True
                    if observation and source is server and started and time.monotonic()-last_write>=2:
                        observation.change(MODEL_RESPONSE_RECEIVED);last_write=time.monotonic()
                    (server if source is client else client).sendall(data)
    except (OSError, ValueError):
        return
    finally:
        if observation and started: observation.change(MODEL_REQUEST_END)


def serve_resident_model_proxy(listener, directory, observation=None):
    """사용권 보유자가 격리된 대화에 제공하는 유닉스 소켓 중계기."""
    while True:
        try:
            client, _ = listener.accept()
        except OSError:
            return
        threading.Thread(target=_relay_resident_connection, args=(client, directory, observation), daemon=True).start()
