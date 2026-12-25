"""실제 서버 없이 통합 명령의 HTTP 경계와 기존 서비스 전달 형식을 검증한다."""
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from workflow.common.management_gateway import ManagementCommandGateway
from workflow.common.management_transport import MAXIMUM_GATEWAY_BODY_BYTES


def create_command_request(command_body_bytes):
    return SimpleNamespace(
        path='/management/command', command='POST', server=SimpleNamespace(server_port=8770),
        headers={
            'Host': 'localhost:8770', 'Origin': 'http://localhost:8770',
            'Content-Type': 'application/json; charset=utf-8', 'Content-Length': str(len(command_body_bytes)),
        },
        rfile=io.BytesIO(command_body_bytes), wfile=io.BytesIO(),
        send_response=Mock(), send_header=Mock(), end_headers=Mock(),
    )


class ManagementHttpAdapterTests(unittest.TestCase):
    def setUp(self):
        self.mock_service_handler = Mock()
        self.command_gateway_instance = ManagementCommandGateway({'dwpose': self.mock_service_handler})
        self.valid_request_body = json.dumps({
            'service': 'dwpose', 'command': 'generate', 'payload': {'prompt': '테스트'},
        }).encode()

    def test_invalid_headers_are_rejected_before_reading_body(self):
        for invalid_header_values in [
            {'Content-Length': '0'}, {'Content-Length': str(MAXIMUM_GATEWAY_BODY_BYTES + 1)},
            {'Host': 'localhost:8888'}, {'Origin': 'http://127.0.0.1:8770'}, {'Content-Type': 'text/plain'},
        ]:
            with self.subTest(headers=invalid_header_values):
                current_http_request = create_command_request(self.valid_request_body)
                current_http_request.headers.update(invalid_header_values)
                self.assertTrue(self.command_gateway_instance.handle(current_http_request))
                self.assertEqual(current_http_request.rfile.tell(), 0)
                current_http_request.send_response.assert_called_once_with(400)
        self.mock_service_handler.assert_not_called()

    def test_invalid_envelope_and_nested_json_never_reach_service(self):
        for invalid_command_body in [
            b'{"service":"dwpose","command":"generate","payload":{},"extra":1}',
            b'{"service":"dwpose","command":"generate","payload":{"step":1,"step":2}}',
            b'{"service":"dwpose","command":"generate","payload":{"step":1e999}}',
            b'{"service":"dwpose","command":"generate","payload":[]}',
            b'{"service":"dwpose","command":null,"payload":{}}',
        ]:
            with self.subTest(body=invalid_command_body):
                current_http_request = create_command_request(invalid_command_body)
                self.assertTrue(self.command_gateway_instance.handle(current_http_request))
                current_http_request.send_response.assert_called_once_with(400)
                self.assertIn('error', json.loads(current_http_request.wfile.getvalue()))
        self.mock_service_handler.assert_not_called()

    def test_forwarded_body_uses_utf8_length_and_keeps_other_headers(self):
        current_http_request = create_command_request(self.valid_request_body)
        current_http_request.headers['X-Request-ID'] = 'sample'
        self.command_gateway_instance.handle(current_http_request)
        forwarded_service_request = self.mock_service_handler.call_args.args[0]
        forwarded_body_bytes = forwarded_service_request.rfile.read()
        self.assertEqual(json.loads(forwarded_body_bytes), {'prompt': '테스트'})
        self.assertEqual(forwarded_service_request.headers.get_all('Content-Length'), [str(len(forwarded_body_bytes))])
        self.assertEqual(forwarded_service_request.headers.get_all('Content-Type'), ['application/json'])
        self.assertEqual(forwarded_service_request.headers['X-Request-ID'], 'sample')
        self.assertEqual(current_http_request.headers['Content-Length'], str(len(self.valid_request_body)))

    def test_disconnect_during_service_response_does_not_send_error(self):
        def send_partial_response(forwarded_service_request):
            forwarded_service_request.send_response(200)
            raise BrokenPipeError

        self.mock_service_handler.side_effect = send_partial_response
        current_http_request = create_command_request(self.valid_request_body)
        self.assertTrue(self.command_gateway_instance.handle(current_http_request))
        current_http_request.send_response.assert_called_once_with(200)

    def test_disconnect_during_error_response_is_not_retried(self):
        current_http_request = create_command_request(b'{}')
        current_http_request.wfile = Mock()
        current_http_request.wfile.write.side_effect = ConnectionResetError
        self.assertTrue(self.command_gateway_instance.handle(current_http_request))
        current_http_request.send_response.assert_called_once_with(400)
        current_http_request.wfile.write.assert_called_once()
