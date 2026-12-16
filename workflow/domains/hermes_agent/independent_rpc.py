"""독립 Hermes 로컬 웹소켓의 직렬 JSON-RPC 전송.

접속 수명은 호출자가 관리한다. 대화 이벤트는 버리지 않고 호출자에게 전달하며,
전송 실패 후 재전송하지 않는다. 운영 게이트웨이에는 아직 연결하지 않는다.
"""
import json
import inspect
import os
from pathlib import Path
import queue
import re
import stat
import threading
import uuid
from urllib.parse import urlencode


class IndependentRPCError(RuntimeError):
    """응답이 없거나 잘못됐을 때 요청의 결과는 확인되지 않았다."""


class IndependentRPC:
    def __init__(self, websocket, on_event, timeout=30):
        if not callable(on_event) or not 0 < timeout <= 300:
            raise ValueError('이벤트 수신자 또는 시간 제한이 잘못되었습니다.')
        self._websocket = websocket
        self._on_event = on_event
        self._timeout = timeout
        self._state_lock = threading.Lock()
        self._call_lock = threading.Lock()
        self._closed = False
        self._pending_id = None
        self._pending = None
        self._sessions = {}
        self._recovering_sessions = set()
        self._epoch = None
        self._reader = threading.Thread(target=self._read_loop, name='hermes-rpc-reader', daemon=True)
        self._reader.start()

    def _fail(self):
        with self._state_lock:
            if self._closed:
                return
            self._closed = True
            self._sessions.clear()
            self._recovering_sessions.clear()
            self._epoch = None
            pending = self._pending
            if pending is not None:
                try:
                    pending.put_nowait(None)
                except queue.Full:
                    pass
        try:
            self._websocket.close()
        except Exception:
            pass

    def close(self):
        self._fail()
        if threading.current_thread() is not self._reader:
            self._reader.join(timeout=5)

    def register_runtime_session(self, session_id, stored_session_id, runtime_session_id):
        """확인된 생성 응답의 ID를 이 연결의 수명에 한정한다."""
        with self._state_lock:
            if self._closed or self._epoch is None:
                return False
            value = (session_id, stored_session_id)
            previous = self._sessions.get(runtime_session_id)
            if previous is not None and previous != value:
                raise IndependentRPCError('Hermes 실행 세션 소유권이 충돌합니다.')
            self._sessions[runtime_session_id] = value
            return True

    def owns_runtime_session(self, session_id, stored_session_id, runtime_session_id):
        with self._state_lock:
            return (not self._closed and runtime_session_id not in self._recovering_sessions
                    and self._sessions.get(runtime_session_id) == (session_id, stored_session_id))

    def begin_session_recovery(self, session_id, stored_session_id, runtime_session_id):
        with self._state_lock:
            if self._closed or self._epoch is None or runtime_session_id in self._sessions:
                return False
            self._sessions[runtime_session_id] = (session_id, stored_session_id)
            self._recovering_sessions.add(runtime_session_id)
            return True

    def owns_recovering_session(self, session_id, stored_session_id, runtime_session_id):
        with self._state_lock:
            return (not self._closed and runtime_session_id in self._recovering_sessions
                    and self._sessions.get(runtime_session_id) == (session_id, stored_session_id))

    def finish_session_recovery(self, session_id, stored_session_id, runtime_session_id):
        with self._state_lock:
            if (self._closed or runtime_session_id not in self._recovering_sessions
                    or self._sessions.get(runtime_session_id) != (session_id, stored_session_id)):
                return False
            self._recovering_sessions.remove(runtime_session_id)
            return True

    def current_epoch(self):
        with self._state_lock:
            return None if self._closed else self._epoch

    def _read_loop(self):
        try:
            while True:
                frame = self._websocket.recv()
                if not isinstance(frame, str) or len(frame.encode()) > 4 * 1024 * 1024:
                    raise ValueError('RPC 응답 크기 또는 형식 오류')
                data = json.loads(frame)
                if not isinstance(data, dict) or data.get('jsonrpc') != '2.0':
                    raise ValueError('RPC 응답 형식 오류')
                if data.get('method') == 'event' and 'id' not in data:
                    params = data.get('params')
                    if isinstance(params, dict) and params.get('type') == 'gateway.ready':
                        payload = params.get('payload')
                        epoch = payload.get('replay_epoch') if isinstance(payload, dict) else None
                        if not isinstance(epoch, str) or not re.fullmatch(r'[0-9a-f]{32}', epoch):
                            raise ValueError('서버 이벤트 세대 형식 오류')
                        with self._state_lock:
                            if self._epoch is not None and self._epoch != epoch:
                                raise ValueError('서버 이벤트 세대 변경')
                            self._epoch = epoch
                    self._on_event(data)
                    continue
                with self._state_lock:
                    if self._closed:
                        return
                    if self._pending is None or data.get('id') != self._pending_id:
                        raise ValueError('예상하지 못한 RPC 응답')
                    self._pending.put_nowait(data)
        except Exception:
            self._fail()

    def call(self, method, params):
        if method not in ('gateway.ping', 'session.create', 'slime.session.attach', 'prompt.submit', 'session.events.since', 'session.interrupt') or not isinstance(params, dict):
            raise ValueError('RPC 요청 형식 오류')
        request_id = uuid.uuid4().hex
        request = json.dumps({'jsonrpc': '2.0', 'id': request_id, 'method': method, 'params': params}, ensure_ascii=False)
        if len(request.encode()) > 1024 * 1024:
            raise ValueError('RPC 요청 크기 초과')
        if threading.current_thread() is self._reader:
            raise IndependentRPCError('이벤트 수신기에서 동기 RPC를 호출할 수 없습니다.')
        with self._call_lock:
            pending = queue.Queue(maxsize=1)
            with self._state_lock:
                if self._closed:
                    raise IndependentRPCError('연결이 종료되었습니다.')
                self._pending_id, self._pending = request_id, pending
            try:
                self._websocket.send(request)
                data = pending.get(timeout=self._timeout)
                if data is None or 'error' in data or not isinstance(data.get('result'), dict):
                    raise ValueError('RPC 응답을 확인할 수 없습니다.')
                return data['result']
            except Exception as error:
                self._fail()
                raise IndependentRPCError('Hermes RPC 결과를 확인할 수 없습니다.') from error
            finally:
                with self._state_lock:
                    self._pending_id, self._pending = None, None


def connect_local_hermes(port, token, on_event, *, timeout=30):
    """고정 루프백에만 접속한다. 토큰은 로그나 반환값에 포함하지 않는다."""
    if type(port) is not int or not 1 <= port <= 65535:
        raise ValueError('포트 형식 오류')
    if not isinstance(token, str) or not token or len(token) > 4096:
        raise ValueError('인증 토큰 형식 오류')
    if not callable(on_event) or not 0 < timeout <= 300:
        raise ValueError('이벤트 수신자 또는 시간 제한이 잘못되었습니다.')
    from websockets.sync.client import connect
    url = f'ws://127.0.0.1:{port}/api/ws?' + urlencode({'token': token})
    # URL을 포함하는 라이브러리 오류가 바깥으로 전파되지 않게 한다.
    try:
        socket = connect(url, open_timeout=timeout, close_timeout=5, max_size=4 * 1024 * 1024, proxy=None)
    except Exception:
        raise IndependentRPCError('Hermes 서버에 연결할 수 없습니다.') from None
    return IndependentRPC(socket, on_event, timeout)


def validate_private_unix_socket(path):
    """직접 부모와 소켓의 소유권을 확인한다. 상위 조상은 호출자가 신뢰해야 한다."""
    path = Path(path)
    if not path.is_absolute() or path.name in ('', '.', '..'):
        raise ValueError('Hermes 소켓 경로 오류')
    try:
        parent, target = path.parent.lstat(), path.lstat()
        if (not stat.S_ISDIR(parent.st_mode) or parent.st_uid != os.geteuid() or stat.S_IMODE(parent.st_mode) & 0o077
                or not stat.S_ISSOCK(target.st_mode) or target.st_uid != os.geteuid()
                or stat.S_IMODE(target.st_mode) & 0o077):
            raise ValueError('Hermes 소켓 권한 오류')
    except OSError:
        raise ValueError('Hermes 소켓을 확인할 수 없습니다.') from None
    return path


def connect_unix_hermes(path, token, on_event, *, timeout=30):
    """소유자 전용 Unix 소켓에 연결한다. 프로세스 신원은 별도 확인해야 한다."""
    path = validate_private_unix_socket(path)
    if not isinstance(token, str) or not token or len(token) > 4096:
        raise ValueError('인증 토큰 형식 오류')
    if not callable(on_event) or isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 0 < timeout <= 300:
        raise ValueError('이벤트 수신자 또는 시간 제한이 잘못되었습니다.')
    from websockets.sync.client import unix_connect
    url = 'ws://127.0.0.1/api/ws?' + urlencode({'token': token})
    try:
        # websockets 17의 기본 동작은 deprecated이며 15에는 legacy 인자가 없다.
        compatibility = {'legacy': True} if 'legacy' in inspect.signature(unix_connect).parameters else {}
        socket = unix_connect(path=str(path), uri=url, open_timeout=timeout, close_timeout=5,
                              max_size=4 * 1024 * 1024, proxy=None, **compatibility)
    except Exception:
        raise IndependentRPCError('Hermes 서버에 연결할 수 없습니다.') from None
    return IndependentRPC(socket, on_event, timeout)
