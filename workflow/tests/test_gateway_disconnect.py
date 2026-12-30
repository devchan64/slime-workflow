import io
import json
import unittest
from unittest.mock import MagicMock, patch

from workflow.common.management_gateway import ManagementCommandGateway


class DisconnectHandler:
    path = '/management/command'
    command = 'POST'
    def __init__(self):
        body = json.dumps({'service':'agent-hub', 'command':'agent-hub-hub-status', 'payload':{'agent':'codex'}}).encode()
        self.headers = {'Origin':'http://127.0.0.1:8771', 'Content-Type':'application/json', 'Content-Length':str(len(body))}
        self.rfile = io.BytesIO(body)
        self.responses = []
    def send_response(self, status): self.responses.append(status)
    def send_header(self, *args): pass
    def end_headers(self): raise BrokenPipeError('closed')


class GatewayDisconnectTest(unittest.TestCase):
    def health_handler(self):
        from gateway.server import create_gateway_request_handler
        handler_type = create_gateway_request_handler(MagicMock())
        handler = object.__new__(handler_type)
        handler.command = 'GET'
        handler.path = '/management/health'
        handler.server = MagicMock(agent_hub_mcp=None, minimax_preferred=False)
        handler.close_connection = False
        handler.send_response = MagicMock()
        handler.send_header = MagicMock()
        handler.end_headers = MagicMock()
        handler.wfile = MagicMock()
        return handler

    @patch('gateway.server.validate_management_http_request')
    def test_health_disconnect_closes_without_retry(self, validate):
        for error in (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            for during_headers in (True, False):
                with self.subTest(error=error, headers=during_headers):
                    handler = self.health_handler()
                    send = handler.end_headers if during_headers else handler.wfile.write
                    send.side_effect = error()
                    handler.do_GET()
                    handler.send_response.assert_called_once_with(200)
                    self.assertTrue(handler.close_connection)
                    self.assertEqual(handler.wfile.write.call_count, int(not during_headers))

    @patch('gateway.server.validate_management_http_request')
    def test_health_other_io_failure_still_propagates(self, validate):
        handler = self.health_handler()
        handler.wfile.write.side_effect = OSError('unexpected')
        with self.assertRaisesRegex(OSError, 'unexpected'):
            handler.do_GET()


    @patch('workflow.common.management_gateway.validate_loopback_request_host', return_value='http://127.0.0.1:8771')
    def test_disconnected_success_does_not_send_second_response(self, _validate):
        handler = DisconnectHandler()
        def execute(*args, **kwargs):
            handler.send_response(200)
            raise BrokenPipeError('closed')
        with patch('workflow.common.management_gateway.execute_management_command', side_effect=execute):
            self.assertTrue(ManagementCommandGateway({}).handle(handler))
        self.assertEqual(handler.responses, [200])

    @patch('workflow.common.management_gateway.validate_loopback_request_host', return_value='http://127.0.0.1:8771')
    def test_disconnect_during_error_response_does_not_escape(self, _validate):
        handler = DisconnectHandler()
        with patch('workflow.common.management_gateway.execute_management_command', side_effect=ValueError('bad input')):
            self.assertTrue(ManagementCommandGateway({}).handle(handler))
        self.assertEqual(handler.responses, [400])


class HermesGatewayTimeoutTest(unittest.TestCase):
    def test_peer_conversation_has_longer_timeout_only_for_peer_calls(self):
        from workflow.tests.test_hermes_mcp import hermes_module_value
        response = MagicMock()
        response.read.return_value = b'{}'
        opener = MagicMock()
        opener.open.return_value.__enter__.return_value = response
        with patch.object(hermes_module_value.urllib.request, 'build_opener', return_value=opener):
            hermes_module_value.send_gateway_command('agent-hub', 'agent-hub-chat-with-peer', {})
            self.assertEqual(opener.open.call_args.kwargs['timeout'], 1230)
            hermes_module_value.send_gateway_command('agent-hub', 'agent-hub-read-messages', {})
            self.assertEqual(opener.open.call_args.kwargs['timeout'], 30)

if __name__ == '__main__': unittest.main()
