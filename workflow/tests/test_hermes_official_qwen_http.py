from contextlib import contextmanager
from http.client import HTTPResponse, IncompleteRead
import io
import json
import socket
import threading
import unittest
from unittest.mock import patch

from workflow.domains.hermes_agent.official_qwen_http import handle_qwen_connection


class OfficialQwenHttpTests(unittest.TestCase):
    def _exchange(self, request, connector):
        client, accepted = socket.socketpair()
        client.settimeout(3)
        errors = []
        def serve():
            try:
                with accepted:
                    handle_qwen_connection(accepted, session_id='a' * 32, resident_id='resident_123', token='a' * 64)
            except BaseException as error:
                errors.append(error)
        with patch('workflow.domains.hermes_agent.official_qwen_http.connect_verified_qwen', side_effect=connector):
            thread = threading.Thread(target=serve)
            thread.start()
            try:
                client.sendall(request)
                client.shutdown(socket.SHUT_WR)
                chunks = []
                while chunk := client.recv(65536): chunks.append(chunk)
            finally:
                client.close()
                thread.join(3)
            self.assertFalse(thread.is_alive())
            self.assertFalse(errors)
        return b''.join(chunks)

    def test_stream_relay_keeps_lease_and_does_not_forward_bearer(self):
        for model in ('hermes-local', 'qwen3.8-27b-local'):
            with self.subTest(model=model):
                self._check_stream_relay(model)

    def _check_stream_relay(self, model):
        backend, peer = socket.socketpair()
        peer.settimeout(3)
        events, payloads = [], []
        @contextmanager
        def connector(session, resident, *, root):
            self.assertEqual((session, resident), ('a' * 32, 'resident_123'))
            events.append('lease-open')
            try:
                with backend: yield backend
            finally:
                events.append('lease-close')
        def upstream():
            with peer:
                raw = b''
                while b'\r\n\r\n' not in raw: raw += peer.recv(65536)
                head, body = raw.split(b'\r\n\r\n', 1)
                size = int(next(line.split(b':', 1)[1] for line in head.split(b'\r\n') if line.lower().startswith(b'content-length:')))
                while len(body) < size: body += peer.recv(65536)
                payloads.append((head, body))
                peer.sendall(b'HTTP/1.1 200 OK\r\nContent-Type: text/event-stream\r\nContent-Length: 12\r\n\r\ndata: hi\n\n!!')
                events.append('upstream-sent')
        thread = threading.Thread(target=upstream)
        thread.start()
        body = json.dumps({'model': model, 'messages': [{'role': 'user', 'content': '한글 qwen3.8-27b-local'}], 'stream': True}).encode()
        request = (b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\nAuthorization: Bearer '
                   + b'a' * 64 + b'\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)
        result = self._exchange(request, connector)
        thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertIn(b'200 OK', result)
        self.assertTrue(result.endswith(b'data: hi\n\n!!'))
        self.assertNotIn(b'Authorization', payloads[0][0])
        self.assertEqual(json.loads(payloads[0][1]), json.loads(body) | {'model': 'hermes-local'})
        self.assertIn(b'Content-Length: ' + str(len(payloads[0][1])).encode(), payloads[0][0])
        self.assertEqual(events[0], 'lease-open')
        self.assertEqual(events[-1], 'lease-close')

    def test_bad_auth_and_ambiguous_or_wrong_model_never_acquire_lease(self):
        calls = []
        def connector(*args, **kwargs):
            calls.append(args)
            raise AssertionError('검증 전 GPU 연결')
        valid_auth = b'Authorization: Bearer ' + b'a' * 64 + b'\r\n'
        for auth, headers, body, status in [
            (b'Authorization: Bearer wrong\r\n', b'Content-Length: 2\r\n', b'{}', b'401'),
            (valid_auth, b'Content-Length: 2\r\nContent-Length: 2\r\n', b'{}', b'400'),
            (valid_auth, b'Content-Length: 30\r\n', b'{"model":"else","messages":[]}', b'400'),
        ]:
            request = b'POST /v1/chat/completions HTTP/1.1\r\nHost: localhost\r\n' + auth + headers + b'\r\n' + body
            with self.subTest(status=status): self.assertIn(status, self._exchange(request, connector).split(b'\r\n', 1)[0])
        self.assertEqual(calls, [])

    def test_truncated_fixed_length_response_is_not_a_complete_answer(self):
        backend, peer = socket.socketpair()
        @contextmanager
        def connector(*args, **kwargs):
            with backend:
                yield backend
        def upstream():
            with peer:
                peer.recv(65536)
                peer.sendall(b'HTTP/1.1 200 OK\r\nContent-Length: 20\r\n\r\nshort')
        thread = threading.Thread(target=upstream)
        thread.start()
        body = b'{"model":"hermes-local","messages":[]}'
        request = (b'POST /v1/chat/completions HTTP/1.1\r\nAuthorization: Bearer '
                   + b'a' * 64 + b'\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)
        raw = self._exchange(request, connector)
        thread.join(3)
        self.assertFalse(thread.is_alive())
        class ResponseSocket:
            def makefile(self, *args, **kwargs):
                return io.BytesIO(raw)
        response = HTTPResponse(ResponseSocket())
        response.begin()
        with self.assertRaises(IncompleteRead):
            response.read()

    def test_chunked_response_keeps_end_marker_and_rejects_truncation(self):
        for complete in (True, False):
            with self.subTest(complete=complete):
                backend, peer = socket.socketpair()
                @contextmanager
                def connector(*args, **kwargs):
                    with backend:
                        yield backend
                def upstream():
                    with peer:
                        peer.recv(65536)
                        peer.sendall(b'HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n'
                                     + (b'5\r\nhello\r\n0\r\n\r\n' if complete else b'5\r\nhello\r\n'))
                thread = threading.Thread(target=upstream)
                thread.start()
                body = b'{"model":"hermes-local","messages":[]}'
                request = (b'POST /v1/chat/completions HTTP/1.1\r\nAuthorization: Bearer '
                           + b'a' * 64 + b'\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)
                raw = self._exchange(request, connector)
                thread.join(3)
                self.assertFalse(thread.is_alive())
                class ResponseSocket:
                    def makefile(self, *args, **kwargs):
                        return io.BytesIO(raw)
                response = HTTPResponse(ResponseSocket())
                response.begin()
                if complete:
                    self.assertEqual(response.read(), b'hello')
                else:
                    with self.assertRaises(IncompleteRead):
                        response.read()


class DesktopQwenTests(unittest.TestCase):
    def test_no_reservation_for_browser_missing_key_or_other_model(self):
        from email.message import Message
        from unittest.mock import Mock
        from workflow.domains.hermes_agent import official_qwen_http as http
        token = 'a' * 64
        for origin, key, model, status in [('http://localhost', token, 'hermes-local', 403),
                                           (None, 'wrong', 'hermes-local', 401),
                                           (None, token, 'other', 400)]:
            body = json.dumps({'model': model, 'messages': []}).encode()
            handler = Mock(headers=Message(), rfile=io.BytesIO(body))
            handler.server.server_port = 8771
            handler.headers['Host'] = '127.0.0.1:8771'
            handler.headers['Authorization'] = 'Bearer ' + key
            handler.headers['Content-Length'] = str(len(body))
            if origin:
                handler.headers['Origin'] = origin
            with patch('workflow.domains.hermes_agent.openai_bridge.read_api_key', return_value=token), \
                    patch.object(http, '_desktop_connection') as connect:
                http.handle_desktop_qwen(handler)
                handler.send_response.assert_called_once_with(status)
                connect.assert_not_called()

    def test_single_reservation_waits_for_ready_and_fails_closed(self):
        from workflow.domains.hermes_agent import official_qwen_http as http, resident_queue as queue
        for end in ['ready', 'failed']:
            with patch('workflow.domains.hermes_agent.service.validate_hermes_runtime_ready'), \
                    patch.object(queue, 'ensure_session_resident', return_value={'state':'accepted','id':'job'}) as reserve, \
                    patch.object(queue, 'inspect_resident', side_effect=[{'state':s} for s in ('queued','running',end)]), \
                    patch('select.poll') as poll, patch.object(http, 'connect_verified_qwen') as connect:
                poll.return_value.poll.return_value = []
                if end == 'ready':
                    http._desktop_connection(1)
                    connect.assert_called_once_with(queue.DESKTOP_OWNER, 'job')
                else:
                    with self.assertRaises(ValueError):
                        http._desktop_connection(1)
                    connect.assert_not_called()
                reserve.assert_called_once()
                self.assertEqual(reserve.call_args.args[0], queue.DESKTOP_OWNER)

    def test_disconnected_retry_does_not_start_inference(self):
        from workflow.domains.hermes_agent import official_qwen_http as http, resident_queue as queue
        client, server = socket.socketpair()
        with client, server, patch('workflow.domains.hermes_agent.service.validate_hermes_runtime_ready'), \
                patch.object(queue, 'ensure_session_resident', return_value={'state':'accepted','id':'job'}), \
                patch.object(queue, 'inspect_resident', return_value={'state':'ready'}), \
                patch.object(http, 'connect_verified_qwen') as connect:
            client.close()
            with self.assertRaises(ConnectionAbortedError):
                http._desktop_connection(server)
            connect.assert_not_called()
