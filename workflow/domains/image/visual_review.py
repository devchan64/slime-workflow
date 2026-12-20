"""로컬 Qwen3.8 GGUF와 비전 프로젝터로 PNG를 검수한다."""
import base64
import ctypes
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time

from PIL import Image

from workflow.common import hermes_model_download as assets

ROOT = Path(__file__).resolve().parents[3]
MODEL_ID = 'Qwen/Qwen3.8-27B'


class ReviewConnection(http.client.HTTPConnection):
    def __init__(self, endpoint, timeout):
        super().__init__('localhost', timeout=timeout)
        self.endpoint = endpoint

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(self.endpoint)


def image_input(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError('검수할 이미지 해시 불일치')
    with Image.open(io.BytesIO(data), formats=['PNG']) as image:
        image.thumbnail((768, 768))
        output = io.BytesIO()
        image.convert('RGB').save(output, format='PNG')
    encoded = base64.b64encode(output.getvalue()).decode('ascii')
    return {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + encoded}}


def observe(path, expected_hash, reference=None, reference_hash=None):
    result = image_input(path, expected_hash)
    content = [result]
    question = 'Describe visible subjects, count, colors, composition, background and style.'
    if reference is not None:
        content.insert(0, image_input(reference, reference_hash))
        question = ('Image 1 is the reference and image 2 the result. Compare their subjects, poses, '
                    'layout and visible differences. For a visible longsword compare grip, hand and tip positions.')
    content.append({'type': 'text', 'text': question + ' Report only visible evidence. Say when unclear.'})
    if not assets.inspect_hermes_model_files():
        raise ValueError('Qwen 모델 준비 상태를 확인하세요.')
    folder = assets.current_hermes_model_directory()
    weights = folder / assets.HERMES_MODEL_FILENAME
    projector = folder / assets.QWEN_PROJECTOR_FILENAME
    with projector.open('rb') as source:
        if hashlib.file_digest(source, 'sha256').hexdigest() != assets.QWEN_PROJECTOR_SHA256:
            raise ValueError('Qwen 비전 프로젝터 해시 불일치')
    runtime = ROOT / '.local/writer-agent'
    manifest = json.loads((runtime / 'prepared.json').read_text())
    binary = runtime / ('llama.cpp-' + manifest['server_release_name']) / 'build-rocm/bin/llama-server'
    with binary.open('rb') as source:
        if hashlib.file_digest(source, 'sha256').hexdigest() != manifest['server_binary_sha256']:
            raise ValueError('검수 실행기 해시 불일치')
    env = dict(os.environ, LD_LIBRARY_PATH=os.pathsep.join([str(binary.parent), *manifest['runtime_library_paths']]))
    payload = json.dumps({'messages': [{'role': 'user', 'content': content}], 'temperature': 0,
                          'max_tokens': 250, 'chat_template_kwargs': {'enable_thinking': False}})
    parent = os.getpid()
    def stop_with_worker():
        # The scheduler may kill the worker on timeout. Release the model with it.
        ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0)
        if os.getppid() != parent:
            os._exit(1)

    with tempfile.TemporaryDirectory(prefix='qwen-review-') as temporary:
        endpoint = str(Path(temporary) / 'review.sock')
        args = [str(binary), '-m', str(weights), '--mmproj', str(projector), '--host', endpoint,
                '--device', 'none', '-ngl', '0', '--no-mmproj-offload', '-t', '6', '-c', '4096',
                '-np', '1', '--no-warmup', '--reasoning-budget', '0']
        process = subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL, stderr=sys.stderr,
                                   preexec_fn=stop_with_worker)
        try:
            deadline = time.monotonic() + 90
            while True:
                if process.poll() is not None:
                    raise RuntimeError('Qwen 검수 실행기 시작 실패')
                connection = ReviewConnection(endpoint, timeout=3)
                try:
                    connection.request('GET', '/health')
                    response = connection.getresponse()
                    response.read()
                    if response.status == 200:
                        break
                except (FileNotFoundError, ConnectionRefusedError):
                    pass
                finally:
                    connection.close()
                if time.monotonic() >= deadline:
                    raise TimeoutError('Qwen 검수 실행기 시작 시간 초과')
                time.sleep(0.25)
            connection = ReviewConnection(endpoint, timeout=240)
            try:
                connection.request('POST', '/v1/chat/completions', payload, {'Content-Type': 'application/json'})
                response = connection.getresponse()
                if response.status != 200:
                    raise RuntimeError(f'Qwen 이미지 검수 응답 오류 ({response.status})')
                caption = json.load(response)['choices'][0]['message']['content']
            finally:
                connection.close()
        finally:
            process.kill()
            process.wait()
    if not isinstance(caption, str) or not caption.strip():
        raise ValueError('시각 모델 관찰 결과 누락')
    return {'model': MODEL_ID, 'revision': assets.HERMES_MODEL_REVISION, 'image_sha256': expected_hash, 'observation': caption.strip()}


if __name__ == '__main__':
    print(json.dumps(observe(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3]) if len(sys.argv)>3 else None,
                             sys.argv[4] if len(sys.argv)>3 else None), ensure_ascii=False))
