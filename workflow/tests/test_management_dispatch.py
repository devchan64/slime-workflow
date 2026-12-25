"""실제 작업을 시작하지 않고 관리 명령의 실행 경로와 응답 책임을 검증한다."""
import io
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from workflow.common import management_gateway as gateway


class ManagementDispatchTests(unittest.TestCase):
    def test_explicit_server_disables_local_animation_execution(self):
        with patch('workflow.domains.character_animation.character_animation_jobs.execute_animation_command') as local_animation_call, \
                patch.object(gateway, 'call_management_api') as remote_gateway_call:
            gateway.execute_management_command('character-animation', 'anchor-history', {})
            local_animation_call.assert_called_once_with('anchor-history', {})
            remote_gateway_call.assert_not_called()
            gateway.execute_management_command('character-animation', 'anchor-history', {}, 'http://127.0.0.1:8771')
            remote_gateway_call.assert_called_once()
            self.assertEqual(local_animation_call.call_count, 1)

    def test_regular_service_owns_response(self):
        original_request_handler = SimpleNamespace(headers={'Origin': 'http://localhost'})
        regular_service_handler = Mock(return_value='sent')
        with patch('workflow.common.management_transport.send_management_json_response') as gateway_json_sender:
            dispatch_return_value = gateway.execute_management_command(
                'dwpose', 'generate', {'prompt': 'sample'},
                gateway_request_handler=original_request_handler,
                service_handler_values={'dwpose': regular_service_handler},
            )
        gateway_json_sender.assert_not_called()
        self.assertEqual(dispatch_return_value, 'sent')
        forwarded_service_request = regular_service_handler.call_args.args[0]
        self.assertEqual(forwarded_service_request.path, '/dwpose/jobs')
        self.assertEqual(json.load(forwarded_service_request.rfile), {'prompt': 'sample'})

    def test_inventory_sends_single_response_without_regular_service(self):
        inventory_http_handler = Mock(wfile=io.BytesIO())
        regular_service_handler = Mock()
        with patch('workflow.common.model_file_inventory.list_model_inventory_files', return_value=['sample']):
            gateway.execute_management_command(
                'model-downloads', 'download-inventory', {},
                gateway_request_handler=inventory_http_handler,
                service_handler_values={'model-downloads': regular_service_handler},
            )
        regular_service_handler.assert_not_called()
        inventory_http_handler.send_response.assert_called_once_with(200)
        self.assertEqual(json.loads(inventory_http_handler.wfile.getvalue()), {'models': ['sample']})
