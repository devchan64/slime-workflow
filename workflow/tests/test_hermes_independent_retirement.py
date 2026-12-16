import os
import http.server
import json
import socketserver
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from workflow.domains.hermes_agent.independent_admission import IndependentAdmission
from workflow.domains.hermes_agent.independent_retirement import LocalRetirementHTTP, UnixRetirementHTTP, prepare_and_commit_retirement, request_owned_stop
from workflow.domains.hermes_agent.independent_admission import AdmissionConflict


class IndependentRetirementTests(unittest.TestCase):
    def test_unix_http_sends_only_allowed_authenticated_requests(self):
        calls = []
        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                calls.append((self.path, self.headers.get('X-Hermes-Session-Token'), None))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                calls.append((self.path, self.headers.get('X-Hermes-Session-Token'), body))
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            def log_message(self, *args):
                pass
        with tempfile.TemporaryDirectory(prefix='hermes-retirement-') as directory:
            path = Path(directory) / 'rpc.sock'
            with socketserver.UnixStreamServer(str(path), Handler) as server:
                path.chmod(0o600)
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    client = UnixRetirementHTTP(path, 'fixture-token', timeout=2)
                    self.assertEqual(client('GET', '/api/host/identity', None), {'ok': True})
                    self.assertEqual(client('POST', '/api/health/retirement', {'action': 'prepare'}), {'ok': True})
                    self.assertEqual(client('POST', '/api/health/retirement', {'action': 'commit', 'token': 'fixture-fence'}), {'ok': True})
                    with self.assertRaises(ValueError):
                        client('GET', '/other', None)
                    path.chmod(0o666)
                    with self.assertRaises(ValueError):
                        client('GET', '/api/host/identity', None)
                    self.assertEqual(calls, [('/api/host/identity', 'fixture-token', None),
                                             ('/api/health/retirement', 'fixture-token', {'action': 'prepare'}),
                                             ('/api/health/retirement', 'fixture-token', {'action': 'commit', 'token': 'fixture-fence'})])
                finally:
                    server.shutdown()
                    thread.join(timeout=3)

    def setUp(self):
        self.db = sqlite3.connect(':memory:')
        self.addCleanup(self.db.close)
        self.admission = IndependentAdmission(self.db)
        self.drain = 'a' * 32
        self.process = {'worker_pgid': 1234, 'worker_start_token': '123', 'worker_process_token': 'a' * 32,
                        'boot_id': str(uuid.uuid4()), 'pid_namespace': 'pid:[123]'}

    def test_commit_once_after_identity_and_idle(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(os.close, write_fd)
        calls = []
        def http(method, path, body):
            calls.append((method, path, body))
            if path == '/api/host/identity':
                return {'ok': True, 'pid': 1234, 'role': 'serve', 'servesSpa': False}
            return {'ok': True, 'idle': True, 'token': 'test-token'} if body['action'] == 'prepare' else {'ok': True}
        with patch('workflow.domains.hermes_agent.independent_retirement.open_owned_hermes_process', return_value=read_fd):
            result = prepare_and_commit_retirement(self.admission, self.drain, self.process, http)
        self.assertEqual(result['state'], 'committed')
        self.assertNotIn('token', result)
        self.assertEqual([call[2]['action'] for call in calls if call[2]], ['prepare', 'commit'])
        self.assertTrue(prepare_and_commit_retirement(self.admission, self.drain, self.process, http)['duplicate'])
        self.assertEqual(len(calls), 3)
        with self.assertRaises(ValueError):
            prepare_and_commit_retirement(self.admission, self.drain, {**self.process, 'worker_start_token': '456'}, http)
        with self.assertRaises(AdmissionConflict):
            self.admission.reopen(self.drain)

    def test_unconfirmed_commit_is_not_retried(self):
        read_fd, write_fd = os.pipe()
        self.addCleanup(os.close, write_fd)
        calls = []
        def http(method, path, body):
            calls.append(path)
            if path == '/api/host/identity':
                return {'ok': True, 'pid': 1234, 'role': 'serve', 'servesSpa': False}
            if body['action'] == 'prepare':
                return {'ok': True, 'idle': True, 'token': 'test-token'}
            raise TimeoutError()
        with patch('workflow.domains.hermes_agent.independent_retirement.open_owned_hermes_process', return_value=read_fd):
            result = prepare_and_commit_retirement(self.admission, self.drain, self.process, http)
        self.assertEqual(result['state'], 'unconfirmed')
        self.assertTrue(prepare_and_commit_retirement(self.admission, self.drain, self.process, http)['duplicate'])
        self.assertEqual(len(calls), 3)

    def test_unresolved_admission_prevents_network_call(self):
        self.admission.admit('b' * 32, 'request-123', 'c' * 64)
        def http(*args):
            self.fail('미완료 작업에서 서버를 호출하면 안 됩니다.')
        result = prepare_and_commit_retirement(self.admission, self.drain, self.process, http)
        self.assertEqual(result, {'state': 'waiting', 'unresolved': 1})

    def test_reopened_gate_between_drain_and_record_does_not_contact_server(self):
        begin = self.admission.begin_drain
        def concurrent_reopen(drain_id):
            result = begin(drain_id)
            self.admission.reopen(drain_id)
            self.admission.admit('b' * 32, 'request-123', 'c' * 64)
            return result
        def http(*args):
            self.fail('대기 상태 변경 후 서버에 접속하면 안 됩니다.')
        with patch.object(self.admission, 'begin_drain', side_effect=concurrent_reopen):
            with self.assertRaises(AdmissionConflict):
                prepare_and_commit_retirement(self.admission, self.drain, self.process, http)

    def test_cancelled_gate_between_drain_and_record_does_not_contact_server(self):
        begin = self.admission.begin_drain
        def concurrent_cancel(drain_id):
            result = begin(drain_id)
            self.admission.cancel_drain(drain_id)
            return result
        def http(*args):
            self.fail('취소된 대기에서 서버에 접속하면 안 됩니다.')
        with patch.object(self.admission, 'begin_drain', side_effect=concurrent_cancel):
            with self.assertRaises(AdmissionConflict):
                prepare_and_commit_retirement(self.admission, self.drain, self.process, http)

    def test_http_client_limits_paths_headers_and_response(self):
        class Response:
            status = 200
            def read(self, limit):
                return b'{"ok":true}'
        class Connection:
            def __init__(self, host, port, timeout):
                self.endpoint = (host, port, timeout)
                instances.append(self)
            def request(self, method, path, body, headers):
                self.request_record = (method, path, body, headers)
            def getresponse(self):
                return Response()
            def close(self):
                self.closed = True
        instances = []
        with patch('workflow.domains.hermes_agent.independent_retirement.http.client.HTTPConnection', Connection):
            client = LocalRetirementHTTP(9119, 'secret-token')
            self.assertEqual(client('GET', '/api/host/identity', None), {'ok': True})
            self.assertEqual(instances[0].endpoint[0], '127.0.0.1')
            self.assertEqual(instances[0].request_record[3]['X-Hermes-Session-Token'], 'secret-token')
            self.assertTrue(instances[0].closed)
            with self.assertRaises(ValueError):
                client('GET', '/other', None)
        with self.assertRaises(ValueError):
            LocalRetirementHTTP(9119, 'invalid\nheader')

    @unittest.skipUnless(hasattr(os, 'pidfd_open'), 'pidfd가 필요합니다')
    def test_committed_owned_child_stops_without_claiming_cleanup(self):
        token = uuid.uuid4().hex
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'],
                                 env=dict(os.environ, SLIME_HERMES_PROCESS_TOKEN=token), start_new_session=True)
        try:
            fields = Path(f'/proc/{child.pid}/stat').read_text().rpartition(') ')[2].split()
            record = {'worker_pgid': child.pid, 'worker_start_token': fields[19], 'worker_process_token': token,
                      'boot_id': Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
                      'pid_namespace': os.readlink('/proc/self/ns/pid')}
            def http(method, path, body):
                if path == '/api/host/identity':
                    return {'ok': True, 'pid': child.pid, 'role': 'serve', 'servesSpa': False}
                return {'ok': True, 'idle': True, 'token': 'test-token'} if body['action'] == 'prepare' else {'ok': True}
            self.assertEqual(prepare_and_commit_retirement(self.admission, self.drain, record, http)['state'], 'committed')
            self.assertEqual(request_owned_stop(self.admission, self.drain,
                                               {**record, 'worker_process_token': '0' * 32})['state'], 'unconfirmed')
            self.assertIsNone(child.poll())
            self.assertEqual(request_owned_stop(self.admission, self.drain, record)['state'], 'cleanup_unverified')
            child.wait(timeout=5)
            with self.assertRaises(AdmissionConflict):
                self.admission.reopen(self.drain)
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(timeout=5)
