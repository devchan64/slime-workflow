"""실제 생성 작업을 시작하지 않고 통합 CLI의 접수·대기·취소 계약을 검증한다."""
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from workflow.common import management_gateway as gateway


class GatewayCliJobTests(unittest.TestCase):
    def setUp(self):
        request_file_directory = TemporaryDirectory()
        self.addCleanup(request_file_directory.cleanup)
        command_payload_path = Path(request_file_directory.name) / 'request.json'
        command_payload_path.write_text('{"prompt": "검수"}', encoding='utf-8')
        self.generation_cli_arguments = ['generate', '--payload-file', str(command_payload_path)]
        self.command_output_stream = io.StringIO()
        self.enterContext(contextlib.redirect_stdout(self.command_output_stream))
        self.mock_gateway_command = self.enterContext(patch.object(gateway, 'execute_management_command'))
        self.enterContext(patch.object(gateway.time, 'sleep'))

    def test_detached_generation_returns_after_submission(self):
        self.mock_gateway_command.return_value = {'id': 'sample'}
        exit_status_code = gateway.execute_gateway_arguments('dwpose', [*self.generation_cli_arguments, '--detach'])
        self.assertEqual(exit_status_code, 0)
        self.mock_gateway_command.assert_called_once()
        self.assertEqual(self.mock_gateway_command.call_args.args[:3], ('dwpose', 'generate', {'prompt': '검수'}))
        self.assertEqual(json.loads(self.command_output_stream.getvalue()), {'id': 'sample'})

    def test_duplicate_progress_is_silent_and_pause_is_success(self):
        self.mock_gateway_command.side_effect = [
            {'id': 'sample'}, {'status': 'queued'}, {'status': 'queued'}, {'status': 'running'}, {'status': 'paused'},
        ]
        self.assertEqual(gateway.execute_gateway_arguments('dwpose', self.generation_cli_arguments), 0)
        printed_job_output = self.command_output_stream.getvalue()
        self.assertEqual(printed_job_output.count('queued'), 1)
        self.assertIn('running', printed_job_output)
        self.assertIn('paused', printed_job_output)

    def test_interrupt_requests_cancellation_once(self):
        self.mock_gateway_command.side_effect = [{'id': 'sample'}, KeyboardInterrupt(), {}]
        self.assertEqual(gateway.execute_gateway_arguments('dwpose', self.generation_cli_arguments), 130)
        dispatched_cli_requests = [command_call_record.args[:3] for command_call_record in self.mock_gateway_command.call_args_list]
        self.assertEqual(dispatched_cli_requests, [
            ('dwpose', 'generate', {'prompt': '검수'}),
            ('dwpose', 'status', {'id': 'sample'}),
            ('dwpose', 'cancel', {'id': 'sample'}),
        ])

    def test_invalid_server_is_rejected_before_dispatch(self):
        with self.assertRaisesRegex(ValueError, '관리도구 주소'):
            gateway.execute_gateway_arguments('dwpose', [
                '--server-url', 'http://localhost:8771/unexpected', *self.generation_cli_arguments,
            ])
        self.mock_gateway_command.assert_not_called()
