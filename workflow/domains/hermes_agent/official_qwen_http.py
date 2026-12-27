"""공식 Hermes의 로컬 Qwen 요청을 인증하고 기존 GPU 예약으로 중계한다."""
from workflow.common.hermes_model_routing import COMPLEX_MODEL
from workflow.domains.hermes_agent.gpu_handoff_contract import (
    RESIDENT_MODEL_QUEUED,
    RESIDENT_MODEL_READY,
    RESIDENT_MODEL_RUNNING,
)
from workflow.domains.hermes_agent.session_contract import OFFICIAL_LOCAL_MODEL, QWEN_LOCAL_MODEL_ALIAS
from http.client import HTTPException, HTTPResponse
from http.server import BaseHTTPRequestHandler
import hmac
import json
import re

from workflow.domains.hermes_agent.official_qwen_connection import connect_verified_qwen

RESIDENT_REQUEST_ACCEPTED = 'accepted'
MAX_BODY = 8 * 1024 * 1024


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('중복 JSON 필드')
        result[key] = value
    return result


def _invalid_constant(value):
    raise ValueError('유효하지 않은 JSON 숫자')


def handle_qwen_connection(client, *, session_id, resident_id, token, root=None):
    """인증된 연결 하나를 처리한다. caller가 루프백 리스너와 수명을 관리한다."""
    if not isinstance(token, str) or not re.fullmatch(r'[a-f0-9]{64}', token):
        raise ValueError('프록시 토큰 형식 오류')

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != '/v1/chat/completions':
                return _refuse(self, 404)
            serve_qwen_request(self, token, lambda: connect_verified_qwen(session_id, resident_id, root=root))

    client.settimeout(30)
    Handler(client, ('127.0.0.1', 0), None)


def _refuse(self, status):
    self.send_response(status)
    self.send_header('Content-Length', '0')
    self.send_header('Connection', 'close')
    self.end_headers()
    self.close_connection = True


def serve_qwen_request(self, token, connect):
    self.close_connection = True
    authorization = self.headers.get_all('Authorization', [])
    if len(authorization) != 1 or not authorization[0].isascii() or not hmac.compare_digest(authorization[0], 'Bearer ' + token):
        return _refuse(self, 401)
    lengths = self.headers.get_all('Content-Length', [])
    if (len(lengths) != 1 or not re.fullmatch(r'[0-9]{1,8}', lengths[0])
            or self.headers.get_all('Transfer-Encoding') or self.headers.get_all('Content-Encoding')):
        return _refuse(self, 400)
    length = int(lengths[0])
    if length <= 0 or length > MAX_BODY:
        return _refuse(self, 413)
    body = self.rfile.read(length)
    if len(body) != length:
        return _refuse(self, 400)
    try:
        request = json.loads(body, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
    except (UnicodeError, ValueError):
        return _refuse(self, 400)
    if (not isinstance(request, dict) or request.get('model') not in (OFFICIAL_LOCAL_MODEL, QWEN_LOCAL_MODEL_ALIAS)
            or not isinstance(request.get('messages'), list)):
        return _refuse(self, 400)
    # 공식 프로필의 새 이름만 기존 GPU 서버의 내부 별칭으로 변환한다.
    if request['model'] == QWEN_LOCAL_MODEL_ALIAS:
        request['model'] = OFFICIAL_LOCAL_MODEL
        body = json.dumps(request, separators=(',', ':')).encode('ascii')
        length = len(body)
    started = False
    try:
        with connect() as upstream:
            upstream.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\n'
                             b'Content-Type: application/json\r\nConnection: close\r\nContent-Length: '
                             + str(length).encode('ascii') + b'\r\n\r\n' + body)
            response = HTTPResponse(upstream)
            try:
                response.begin()
                content_type = response.getheader('Content-Type', 'application/json')
                if '\r' in content_type or '\n' in content_type:
                    raise ValueError('잘못된 응답 Content-Type')
                self.send_response(response.status)
                self.send_header('Content-Type', content_type)
                # HTTPResponse de-chunks the body. For a fixed-length upstream,
                # preserve the length so clients can detect premature EOF rather
                # than accepting a truncated answer as a complete response.
                chunked = response.chunked and self.request_version == 'HTTP/1.1'
                if chunked:
                    self.send_header('Transfer-Encoding', 'chunked')
                elif not response.chunked and response.length is not None:
                    self.send_header('Content-Length', str(response.length))
                self.send_header('Connection', 'close')
                self.end_headers()
                started = True
                while True:
                    chunk = response.read1(16384)
                    if not chunk:
                        break
                    if chunked:
                        self.wfile.write(f'{len(chunk):x}\r\n'.encode('ascii') + chunk + b'\r\n')
                    else:
                        self.wfile.write(chunk)
                    self.wfile.flush()
                if chunked:
                    self.wfile.write(b'0\r\n\r\n')
                    self.wfile.flush()
            finally:
                response.close()
    except (OSError, ValueError, HTTPException):
        if not started:
            _refuse(self, 503)


def _desktop_connection(client):
    import select
    import time
    import uuid
    from .resident_queue import DESKTOP_OWNER, ensure_session_resident, inspect_resident
    from .service import validate_hermes_runtime_ready

    validate_hermes_runtime_ready(COMPLEX_MODEL)
    receipt = ensure_session_resident(DESKTOP_OWNER, uuid.uuid4().hex, dflash_enabled=False)
    if receipt.get('state') != RESIDENT_REQUEST_ACCEPTED:
        raise ValueError('공식 프로필의 GPU 예약을 확인할 수 없습니다.')
    resident_id = receipt['id']
    # 모델 대기 중 공식 클라이언트가 연결을 끊고 재시도하면 기존 예약만 공유한다.
    disconnect = select.poll()
    disconnect.register(client, select.POLLRDHUP | select.POLLHUP | select.POLLERR)
    deadline = time.monotonic() + 3600
    while time.monotonic() < deadline:
        state = inspect_resident(resident_id, DESKTOP_OWNER)['state']
        if disconnect.poll(0):
            raise ConnectionAbortedError('공식 모델 요청 연결 종료')
        if state == RESIDENT_MODEL_READY:
            return connect_verified_qwen(DESKTOP_OWNER, resident_id)
        if state not in (RESIDENT_MODEL_QUEUED, RESIDENT_MODEL_RUNNING):
            raise ValueError('공식 프로필의 GPU 예약이 종료되었습니다.')
        if disconnect.poll(2000):
            raise ConnectionAbortedError('공식 모델 요청 연결 종료')
    raise TimeoutError('Qwen 대기 시간 초과')


def handle_desktop_qwen(handler):
    from pathlib import Path
    from workflow.common.management_environment import validate_loopback_request_host
    from .openai_bridge import read_api_key
    if handler.headers.get_all('Origin') or len(handler.headers.get_all('Host', [])) != 1:
        return _refuse(handler, 403)
    try:
        validate_loopback_request_host(handler)
        token = read_api_key(Path.home() / '.hermes/.env', variable='SLIME_QWEN_API_KEY')
        if not re.fullmatch(r'[a-f0-9]{64}', token):
            return _refuse(handler, 503)
    except (OSError, ValueError):
        return _refuse(handler, 503)
    handler.protocol_version = 'HTTP/1.1'
    handler.connection.settimeout(30)
    serve_qwen_request(handler, token, lambda: _desktop_connection(handler.connection))
