"""호스트 전용 OpenAI 요청 경계. 자격 증명을 격리 프로세스에 전달하지 않는다."""
import json
import os
from pathlib import Path
import shlex
import stat
import urllib.error
import urllib.request

from workflow.common.hermes_model_routing import OPENAI_MODELS, SOL_RESPONSES_MODEL
from workflow.domains.hermes_agent.runtime_integrity import (
    OFFICIAL_RUNTIME_HOME, OFFICIAL_RUNTIME_MODE, selected_runtime_mode,
)
from workflow.domains.hermes_agent.worker_event_contract import (
    MODEL_REQUEST_START, MODEL_REQUEST_END, MODEL_RESPONSE_RECEIVED,
)

MODEL = SOL_RESPONSES_MODEL
OPENAI_SERVICE_ORIGIN = 'https://api.openai.com'
CHAT_COMPLETION_PATH = '/v1/chat/completions'
MODEL_RESPONSES_PATH = '/v1/responses'
ENDPOINT = OPENAI_SERVICE_ORIGIN + CHAT_COMPLETION_PATH
RESPONSES_ENDPOINT = OPENAI_SERVICE_ORIGIN + MODEL_RESPONSES_PATH
CHAT_KEY_FILENAME = '.env'
OPENAI_KEY_VARIABLE = 'OPENAI_API_KEY'
OPENAI_KEY_PREFIX = 'sk-'
DEFAULT_REASONING_EFFORT = 'low'
DISABLED_REASONING_EFFORT = 'none'
MAX_REQUEST_BYTES = 8 * 1024 * 1024


def chat_key_path(workflow_root):
    """대화용 키는 선택한 런타임의 파일 한 곳에서만 읽는다."""
    if selected_runtime_mode() == OFFICIAL_RUNTIME_MODE:
        return Path.home() / OFFICIAL_RUNTIME_HOME / CHAT_KEY_FILENAME
    return workflow_root / CHAT_KEY_FILENAME


def read_api_key(path, *, variable=OPENAI_KEY_VARIABLE):
    """권한이 제한된 .env에서 지정한 키만 읽고 셸로 실행하지 않는다."""
    descriptor = os.open(Path(path), os.O_RDONLY | os.O_NOFOLLOW)
    try:
        info = os.fstat(descriptor)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_size > 65536:
            raise ValueError('.env 파일 소유권 또는 권한을 확인하세요.')
        with os.fdopen(descriptor, 'rb', closefd=False) as stream:
            contents = stream.read(65537).decode('utf-8')
        key = None
        for line in contents.splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            name, raw = line.split('=', 1)
            if name.strip().removeprefix('export ').strip() != variable:
                continue
            if key is not None:
                raise ValueError('API 키 설정이 중복되었습니다.')
            try:
                parts = shlex.split(raw, comments=True, posix=True)
            except ValueError:
                raise ValueError('API 키 설정 형식 오류') from None
            if len(parts) != 1:
                raise ValueError('API 키 설정 형식 오류')
            key = parts[0]
        if not key or (variable == OPENAI_KEY_VARIABLE and not key.startswith(OPENAI_KEY_PREFIX)) or not key.isascii() or any(c.isspace() for c in key):
            raise ValueError(f'.env에 유효한 {variable}가 없습니다.')
        return key
    finally:
        os.close(descriptor)


def prepare_chat_request(body, model=MODEL):
    if not isinstance(body, bytes) or len(body) > MAX_REQUEST_BYTES:
        raise ValueError('OpenAI 요청 크기 오류')
    request = json.loads(body)
    if not isinstance(request, dict) or not isinstance(request.get('messages'), list):
        raise ValueError('OpenAI 대화 요청 형식 오류')
    if model not in OPENAI_MODELS.values():
        raise ValueError('지원하지 않는 OpenAI 모델입니다.')
    request['model'] = model
    if model == MODEL:
        if 'max_tokens' in request:
            if 'max_completion_tokens' in request:
                raise ValueError('중복된 출력 한도입니다.')
            request['max_completion_tokens'] = request.pop('max_tokens')
        request['reasoning_effort'] = DEFAULT_REASONING_EFFORT
    else:
        # GPT-4 models used by earlier queued work do not accept this field.
        request.pop('reasoning_effort', None)
    return json.dumps(request, ensure_ascii=False, separators=(',', ':')).encode('utf-8')


def open_chat(body, key_path, *, model=MODEL, opener=urllib.request.urlopen, responses=False):
    """성공 시 응답 스트림을 반환한다. 호출자는 반드시 닫아야 한다."""
    if responses:
        if model != MODEL or not isinstance(body, bytes) or len(body) > MAX_REQUEST_BYTES:
            raise ValueError('Responses 요청 형식 오류')
        record = json.loads(body)
        if not isinstance(record, dict) or 'input' not in record:
            raise ValueError('Responses 입력 형식 오류')
        record['model'] = model
        if record.get('reasoning') is None:
            record['reasoning'] = {'effort': DEFAULT_REASONING_EFFORT}
        elif not isinstance(record['reasoning'], dict) or record['reasoning'].get('effort') == DISABLED_REASONING_EFFORT:
            raise ValueError('지원하지 않는 추론 설정입니다.')
        payload = json.dumps(record, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    else:
        payload = prepare_chat_request(body, model)
    key = read_api_key(key_path)
    request = urllib.request.Request(RESPONSES_ENDPOINT if responses else ENDPOINT, data=payload, method='POST',
        headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
    try:
        return opener(request, timeout=120)
    except urllib.error.HTTPError as error:
        # API 오류 본문과 인증 헤더가 작업 로그로 유출되지 않게 한다.
        try:
            info = json.loads(error.read(8192)).get('error', {})
            error_type = info.get('type') if isinstance(info, dict) else None
            error_param = info.get('param') if isinstance(info, dict) else None
            error_code = info.get('code') if isinstance(info, dict) else None
            if not isinstance(error_type, str) or not error_type.replace('_', '').isalnum(): error_type = None
            if not isinstance(error_param, str) or not error_param.replace('_', '').replace('.', '').isalnum(): error_param = None
            if not isinstance(error_code, str) or not error_code.replace('_', '').isalnum(): error_code = None
        except (ValueError, OSError):
            error_type = error_param = error_code = None
        raise RuntimeError(f'OpenAI API 요청 실패 (HTTP {error.code}, type={error_type}, code={error_code}, param={error_param})') from None
    except urllib.error.URLError:
        raise RuntimeError('OpenAI API 연결 실패') from None


def serve_chat_proxy(listener, resident_directory, key_path, observation=None, model=MODEL):
    """대화 API만 OpenAI로 보내고 로컬 토큰 계산 API는 상주 서버로 중계한다."""
    import threading
    from http.server import BaseHTTPRequestHandler
    from workflow.domains.hermes_agent.resident_client import _relay_resident_connection

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def log_message(self, *args):
            pass
        def do_POST(self):
            if self.path not in (CHAT_COMPLETION_PATH, MODEL_RESPONSES_PATH) or (self.path == MODEL_RESPONSES_PATH and model != MODEL):
                self.send_error(404)
                return
            started = False
            try:
                size = int(self.headers.get('Content-Length', '-1'))
                if size < 0 or size > MAX_REQUEST_BYTES:
                    self.send_error(413)
                    return
                body = self.rfile.read(size)
                if len(body) != size:
                    self.send_error(400)
                    return
                with open_chat(body, key_path, model=model, responses=self.path == MODEL_RESPONSES_PATH) as response:
                    self.send_response(200)
                    self.send_header('Content-Type', response.headers.get('Content-Type', 'application/json'))
                    self.send_header('Connection', 'close')
                    self.end_headers()
                    started = True
                    self.close_connection = True
                    while True:
                        chunk = response.read1(16384)
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        self.wfile.flush()
                        if observation:
                            observation.change(MODEL_RESPONSE_RECEIVED)
            except (OSError, ValueError, RuntimeError) as error:
                print(f'OpenAI 중계 실패: {error if isinstance(error, RuntimeError) else type(error).__name__}', flush=True)
                self.close_connection = True
                if not started:
                    try:
                        # Keep client-side API rejections as 4xx so the SDK does
                        # not retry a malformed request as a transient failure.
                        import re
                        match = re.search(r'HTTP (4\d\d)', str(error)) if isinstance(error, RuntimeError) else None
                        self.send_error(int(match.group(1)) if match else 502, 'OpenAI request failed')
                    except OSError:
                        pass

    def handle(client):
        # Peek without consuming bytes: non-chat requests stay on the original
        # local server, including /apply-template and /tokenize.
        try:
            client.settimeout(15)
            import time
            deadline = time.monotonic() + 15
            while True:
                prefix = client.recv(8192, socket.MSG_PEEK)
                if not prefix:
                    client.close()
                    return
                if b'\n' in prefix:
                    break
                if len(prefix) >= 8192 or time.monotonic() >= deadline:
                    client.close()
                    return
                time.sleep(.005)
            request_line = prefix.split(b'\n', 1)[0].rstrip(b'\r')
            if request_line not in (b'POST /v1/chat/completions HTTP/1.1', b'POST /v1/responses HTTP/1.1'):
                if resident_directory is None:
                    client.close()
                    return
                client.settimeout(None)
                _relay_resident_connection(client, resident_directory, observation)
                return
            client.settimeout(None)
            if observation:
                observation.change(MODEL_REQUEST_START)
            try:
                Handler(client, None, None)
            finally:
                if observation:
                    observation.change(MODEL_REQUEST_END)
                client.close()
        except OSError:
            client.close()

    import socket
    while True:
        try:
            client, _ = listener.accept()
        except OSError:
            return
        threading.Thread(target=handle, args=(client,), daemon=True).start()
