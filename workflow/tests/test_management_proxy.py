"""GUI의 HTTP 중계 경계에서 요청과 응답이 보존되는지 검사한다."""
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from workflow.common import management_transport as transport


class ManagementProxyTests(unittest.TestCase):
    def setUp(self):
        self.gateway_base_address = 'http://localhost:8771'
        self.gateway_connection_factory = self.enterContext(patch.object(transport.http.client, 'HTTPConnection'))
        self.mock_gateway_connection = self.gateway_connection_factory.return_value
        self.mock_gateway_response = self.mock_gateway_connection.getresponse.return_value
        self.mock_gateway_response.status = 202
        self.mock_gateway_response.read.return_value = '접수'.encode()
        self.mock_gateway_response.getheaders.return_value = [
            ('Content-Length', '999'), ('Connection', 'close'), ('X-Tag', 'a'), ('X-Tag', 'b'),
        ]
        self.original_request_bytes = b'{"service": "character-animation", "command":"sheet-update","payload":{}}'
        self.gui_request_handler = SimpleNamespace(
            path='/management/command', command='POST',
            server=SimpleNamespace(server_port=8770), client_address=('127.0.0.1', 4567),
            headers={
                'Host': '127.0.0.1:8770', 'Origin': 'http://127.0.0.1:8770',
                'Content-Length': str(len(self.original_request_bytes)), 'Content-Type': 'application/json',
                'X-Forwarded-For': 'ignored', 'X-Slime-Local-Peer': 'ignored', 'X-Request-ID': 'sample',
            },
            rfile=io.BytesIO(self.original_request_bytes), wfile=io.BytesIO(),
            send_response=Mock(), send_header=Mock(), end_headers=Mock(),
        )

    def test_post_preserves_bytes_and_rebuilds_connection_headers(self):
        self.assertTrue(transport.proxy_management_request(self.gui_request_handler, self.gateway_base_address))
        self.gateway_connection_factory.assert_called_once_with('localhost', 8771, timeout=95)
        self.mock_gateway_connection.request.assert_called_once_with(
            'POST', '/management/command', body=self.original_request_bytes,
            headers={
                'Host': 'localhost:8771', 'Origin': self.gateway_base_address,
                'Content-Type': 'application/json', 'X-Request-ID': 'sample', 'X-Slime-Local-Peer': '4567:8770',
            },
        )
        self.mock_gateway_connection.close.assert_called_once()
        self.gui_request_handler.send_response.assert_called_once_with(202)
        self.assertEqual(self.gui_request_handler.send_header.call_args_list, [
            call('X-Tag', 'a'), call('X-Tag', 'b'), call('Content-Length', '6'),
        ])
        self.assertEqual(self.gui_request_handler.wfile.getvalue(), '접수'.encode())

    def test_invalid_origin_is_rejected_before_read_or_connect(self):
        self.gui_request_handler.headers['Origin'] = 'http://localhost:8770'
        self.assertTrue(transport.proxy_management_request(self.gui_request_handler, self.gateway_base_address))
        self.gui_request_handler.send_response.assert_called_once_with(400)
        self.assertEqual(self.gui_request_handler.rfile.tell(), 0)
        self.gateway_connection_factory.assert_not_called()

    def test_timeout_while_reading_response_never_replays_write(self):
        self.mock_gateway_response.read.side_effect = TimeoutError('timeout')
        self.assertTrue(transport.proxy_management_request(self.gui_request_handler, self.gateway_base_address))
        self.mock_gateway_connection.request.assert_called_once()
        self.mock_gateway_connection.close.assert_called_once()
        self.gui_request_handler.send_response.assert_called_once_with(504)
        self.assertIn('처리 결과를 먼저 확인', json.loads(self.gui_request_handler.wfile.getvalue())['error'])

    def test_malformed_command_uses_default_timeout(self):
        for malformed_request_body in [b'{', b'[]', b'{"service":[]}', b'{"service":"story-editor","command":{}}']:
            with self.subTest(body=malformed_request_body):
                self.assertEqual(transport.gateway_request_timeout('/management/command', malformed_request_body), 30)
