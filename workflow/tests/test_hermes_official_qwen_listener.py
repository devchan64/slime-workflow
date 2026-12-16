from contextlib import closing
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import unittest
from urllib.parse import urlsplit
from unittest.mock import patch

from workflow.domains.hermes_agent.official_qwen_listener import OfficialQwenListener


class OfficialQwenListenerTests(unittest.TestCase):
    def test_scoped_credentials_and_unauthorized_request(self):
        listener = OfficialQwenListener('a' * 32, 'resident_123')
        try:
            creds = listener.credentials()
            self.assertEqual((creds['provider'], creds['model']), ('custom', 'hermes-local'))
            self.assertEqual(len(creds['api_key']), 64)
            url = urlsplit(creds['base_url'])
            self.assertEqual(url.hostname, '127.0.0.1')
            with closing(socket.create_connection((url.hostname, url.port), timeout=3)) as client:
                client.sendall(b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nAuthorization: Bearer wrong\r\nContent-Length: 2\r\n\r\n{}')
                client.settimeout(3)
                self.assertIn(b'401', client.recv(1024).split(b'\r\n', 1)[0])
        finally:
            self.assertTrue(listener.close(timeout=3))
        with self.assertRaises(ValueError): listener.credentials()

    def test_close_refuses_to_claim_drained_until_active_handler_finishes(self):
        started, release = threading.Event(), threading.Event()
        def handler(*args, **kwargs):
            started.set()
            if not release.wait(3): raise AssertionError('handler did not receive release')
        with patch('workflow.domains.hermes_agent.official_qwen_listener.handle_qwen_connection', side_effect=handler):
            listener = OfficialQwenListener('a' * 32, 'resident_123')
            parsed = urlsplit(listener.credentials()['base_url'])
            with closing(socket.create_connection((parsed.hostname, parsed.port), timeout=3)):
                try:
                    self.assertTrue(started.wait(3))
                    self.assertFalse(listener.close(timeout=0))
                    with self.assertRaises(ValueError): listener.credentials()
                finally:
                    release.set()
                self.assertTrue(listener.close(timeout=3))

    def test_invalid_identity_is_rejected_before_listening(self):
        with self.assertRaises(ValueError): OfficialQwenListener('../invalid', 'resident_123')
        with self.assertRaises(ValueError): OfficialQwenListener('a' * 32, '../escape')

    def test_installed_official_openai_sdk_streams_through_listener(self):
        home = Path.home()
        source = home / '.hermes/hermes-agent'
        try:
            revision = subprocess.run(['git', '-C', str(source), 'rev-parse', 'HEAD'], capture_output=True,
                                      text=True, check=True, timeout=10).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            self.skipTest('공식 Hermes 소스를 확인할 수 없습니다.')
        pythons = list((home / '.hermes/installs').glob('*/environments/*/venv/bin/python'))
        if revision != '3158e0779add50282a6fa69e16e4eb2a26a9a623' or len(pythons) != 1:
            self.skipTest('검증 대상 공식 Hermes 환경이 아닙니다.')
        upstream, peer = socket.socketpair()
        failures = []
        @contextmanager
        def connector(*args, **kwargs):
            with upstream: yield upstream
        def fake_model():
            try:
                with peer:
                    peer.settimeout(5)
                    raw = b''
                    while b'\r\n\r\n' not in raw: raw += peer.recv(65536)
                    head, body = raw.split(b'\r\n\r\n', 1)
                    length = int(next(line.split(b':', 1)[1] for line in head.split(b'\r\n') if line.lower().startswith(b'content-length:')))
                    while len(body) < length: body += peer.recv(65536)
                    if json.loads(body)['model'] != 'hermes-local': raise AssertionError('모델 불일치')
                    payload = (b'data: {"id":"test","object":"chat.completion.chunk","created":1,"model":"hermes-local",'
                               b'"choices":[{"index":0,"delta":{"content":"ok"},"finish_reason":null}]}\n\n'
                               b'data: [DONE]\n\n')
                    peer.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nContent-Length: '
                                 + str(len(payload)).encode() + b'\r\n\r\n' + payload)
            except BaseException as error:
                failures.append(error)
        code = '''import json,sys
from openai import OpenAI
c=json.load(sys.stdin)
client=OpenAI(api_key=c['api_key'],base_url=c['base_url'],max_retries=0,timeout=5)
stream=client.chat.completions.create(model='hermes-local',messages=[{'role':'user','content':'hello'}],stream=True)
assert ''.join((item.choices[0].delta.content or '') for item in stream if item.choices)=='ok'
'''
        with patch('workflow.domains.hermes_agent.official_qwen_http.connect_verified_qwen', side_effect=connector):
            listener = OfficialQwenListener('a' * 32, 'resident_123')
            thread = threading.Thread(target=fake_model)
            thread.start()
            try:
                with tempfile.TemporaryDirectory(prefix='hermes-sdk-test-') as directory:
                    env = {'PATH': os.environ.get('PATH', ''), 'HOME': directory, 'PYTHONDONTWRITEBYTECODE': '1',
                           'NO_PROXY': '127.0.0.1,localhost'}
                    result = subprocess.run([str(pythons[0]), '-B', '-c', code], input=json.dumps(listener.credentials()),
                                            env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr[-1200:])
            finally:
                self.assertTrue(listener.close(timeout=5))
                thread.join(5)
            self.assertFalse(thread.is_alive())
            self.assertFalse(failures)
