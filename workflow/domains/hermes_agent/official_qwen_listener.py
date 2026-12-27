"""단일 SLIME 세션에 바인딩된 로컬 Qwen 리스너.

운영 경로에 연결되지 않았다. 호출자는 공식 Hermes 세션 소유권과 GPU 대기열
예약을 확인하고 토큰을 해당 세션에만 전달하며 종료·재시작을 관리해야 한다.
"""
from workflow.domains.hermes_agent.session_contract import OFFICIAL_LOCAL_MODEL, OFFICIAL_LOCAL_PROVIDER
import re
import secrets
import socketserver
import threading
import time

from workflow.domains.hermes_agent.official_qwen_http import handle_qwen_connection


class _Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = False
    request_queue_size = 8

    def __init__(self, session_id, resident_id, token, root):
        self.session_id, self.resident_id, self.token, self.root = session_id, resident_id, token, root
        self.condition = threading.Condition()
        self.active = 0
        self.slots = threading.BoundedSemaphore(8)
        super().__init__(('127.0.0.1', 0), _Handler)

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        with self.condition:
            self.active += 1
        try:
            super().process_request(request, address)
        except BaseException:
            with self.condition:
                self.active -= 1
                self.condition.notify_all()
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            with self.condition:
                self.active -= 1
                self.condition.notify_all()
            self.slots.release()

    def handle_error(self, request, client_address):
        # 요청·키·스택을 일반 로그에 출력하지 않는다.
        pass


class _Handler(socketserver.BaseRequestHandler):
    def handle(self):
        server = self.server
        handle_qwen_connection(self.request, session_id=server.session_id,
                               resident_id=server.resident_id, token=server.token, root=server.root)


class OfficialQwenListener:
    """세션별 포트와 토큰을 발급한다. close()의 False는 활성 연결이 남았다는 뜻이다."""
    def __init__(self, session_id, resident_id, *, root=None):
        if not isinstance(session_id, str) or not re.fullmatch(r'[0-9a-f]{32}', session_id):
            raise ValueError('SLIME 세션 ID 형식 오류')
        if not isinstance(resident_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,80}', resident_id):
            raise ValueError('상주 모델 ID 형식 오류')
        self._server = _Server(session_id, resident_id, secrets.token_hex(32), root)
        self._thread = threading.Thread(target=self._server.serve_forever, kwargs={'poll_interval': 0.1}, daemon=True)
        self._close_lock = threading.Lock()
        self._stopped = False
        try:
            self._thread.start()
        except BaseException:
            self._server.server_close()
            raise

    def credentials(self):
        """인증된 공식 세션 생성 요청에만 전달한다. 일반 로그에 출력하지 않는다."""
        with self._close_lock:
            if self._stopped:
                raise ValueError('종료 중인 Qwen 리스너입니다.')
            return {'provider': OFFICIAL_LOCAL_PROVIDER, 'model': OFFICIAL_LOCAL_MODEL,
                    'base_url': f'http://127.0.0.1:{self._server.server_address[1]}/v1',
                    'api_key': self._server.token}

    def is_accepting(self):
        with self._close_lock:
            return not self._stopped

    def close(self, timeout=0):
        """새 연결을 막고 기존 요청을 기다린다. False면 호출자는 수명을 계속 추적해야 한다."""
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not 0 <= timeout <= 60:
            raise ValueError('대기 시간 형식 오류')
        with self._close_lock:
            if not self._stopped:
                self._stopped = True
                self._server.shutdown()
                self._server.server_close()
                self._thread.join()
        deadline = time.monotonic() + timeout
        with self._server.condition:
            while self._server.active:
                left = deadline - time.monotonic()
                if left <= 0:
                    return False
                self._server.condition.wait(left)
            return True
