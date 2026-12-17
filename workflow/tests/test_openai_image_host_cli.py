"""유료 제출 없이 호스트 이미지 CLI의 실제 브리지 계약을 검증한다."""
import base64
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from workflow.common.management_gateway import execute_gateway_cli, resolve_management_command


TEST_IMAGE_JOB_ID = '2026-12-17_19-00-00-a123bc45'


class TestOpenAIImageHostCLI(unittest.TestCase):
    def setUp(self):
        temporary_workspace = self.enterContext(tempfile.TemporaryDirectory())
        self.workspace_path = Path(temporary_workspace)
        self.jobs_path = self.workspace_path / 'jobs'
        self.prompt_path = self.workspace_path / 'prompt.txt'
        self.prompt_path.write_text('Draw one meadow.\n', encoding='utf-8')
        self.reference_path = self.workspace_path / 'reference.png'
        self.write_reference_image('green')
        self.network_call = self.enterContext(patch('workflow.domains.hermes_agent.openai_image.urllib.request.urlopen'))
        self.key_reader = self.enterContext(patch('workflow.domains.hermes_agent.openai_image.read_api_key', return_value='test-only'))

    def write_reference_image(self, color_name):
        Image.new('RGB', (16, 16), color_name).save(self.reference_path)

    def run_image_cli(self, *argument_values):
        output_buffer = io.StringIO()
        with patch('workflow.domains.hermes_agent.openai_image_host.OPENAI_CLI_JOB_ROOT', self.jobs_path), contextlib.redirect_stdout(output_buffer):
            exit_code = execute_gateway_cli(['command', 'openai-image', *argument_values])
        return exit_code, json.loads(output_buffer.getvalue())

    def generate_arguments(self):
        return ('generate', TEST_IMAGE_JOB_ID, '--prompt-file', str(self.prompt_path), '--reference', str(self.reference_path))

    def test_host_command_help_is_available_without_authentication(self):
        output_buffer = io.StringIO()
        with contextlib.redirect_stdout(output_buffer), self.assertRaises(SystemExit) as command_result:
            execute_gateway_cli(['help', 'openai-image', 'generate'])
        self.assertEqual(command_result.exception.code, 0)
        self.assertIn('--submit', output_buffer.getvalue())
        self.key_reader.assert_not_called()
        self.network_call.assert_not_called()

    def test_preflight_sends_nothing_and_does_not_create_job(self):
        exit_code, prepared_request = self.run_image_cli(*self.generate_arguments())
        self.assertEqual(exit_code, 0)
        self.assertEqual(prepared_request['status'], 'preflight')
        self.assertEqual(prepared_request['job_id'], TEST_IMAGE_JOB_ID)
        self.assertEqual(prepared_request['n'], 1)
        self.assertEqual(len(prepared_request['references']), 1)
        self.assertFalse(self.jobs_path.exists())
        self.key_reader.assert_not_called()
        self.network_call.assert_not_called()

    def test_changed_reference_cannot_submit_reviewed_plan(self):
        _, prepared_request = self.run_image_cli(*self.generate_arguments())
        self.write_reference_image('yellow')
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            self.run_image_cli(*self.generate_arguments(), '--submit', '--expect-plan-sha256', prepared_request['plan_sha256'])
        self.assertFalse(self.jobs_path.exists())
        self.key_reader.assert_not_called()
        self.network_call.assert_not_called()

    def test_corrupt_reference_is_rejected_during_preflight(self):
        self.reference_path.write_bytes(b'not a PNG')
        with self.assertRaisesRegex(ValueError, 'PNG'):
            self.run_image_cli(*self.generate_arguments())
        self.key_reader.assert_not_called()
        self.network_call.assert_not_called()

    def test_submit_once_preserves_receipt_and_reports_original(self):
        raw_image = self.reference_path.read_bytes()
        response_body = json.dumps({'data': [{'b64_json': base64.b64encode(raw_image).decode('ascii')}]}).encode()
        self.network_call.return_value = io.BytesIO(response_body)
        _, prepared_request = self.run_image_cli(*self.generate_arguments())
        submit_arguments = (*self.generate_arguments(), '--submit', '--expect-plan-sha256', prepared_request['plan_sha256'])
        exit_code, submitted_result = self.run_image_cli(*submit_arguments)
        self.assertEqual(exit_code, 0)
        self.assertEqual(submitted_result['status'], 'completed')
        receipt_path = Path(submitted_result['receipt_path'])
        saved_receipt = receipt_path.read_bytes()
        receipt_record = json.loads(saved_receipt)
        self.assertEqual(receipt_record['prompt'], 'Draw one meadow.\n')
        self.assertEqual(receipt_record['reference_sha256s'], [prepared_request['references'][0]['sha256']])
        self.assertEqual(Path(submitted_result['image_path']).read_bytes(), raw_image)
        with self.assertRaisesRegex(ValueError, '재제출'):
            self.run_image_cli(*submit_arguments)
        self.assertEqual(receipt_path.read_bytes(), saved_receipt)
        self.assertEqual(self.run_image_cli('status', TEST_IMAGE_JOB_ID), (0, submitted_result))
        self.key_reader.assert_called_once()
        self.network_call.assert_called_once()

    def test_unknown_result_cannot_be_submitted_again(self):
        self.network_call.side_effect = TimeoutError('test timeout')
        _, prepared_request = self.run_image_cli(*self.generate_arguments())
        submit_arguments = (*self.generate_arguments(), '--submit', '--expect-plan-sha256', prepared_request['plan_sha256'])
        exit_code, submitted_result = self.run_image_cli(*submit_arguments)
        self.assertNotEqual(exit_code, 0)
        self.assertEqual(submitted_result['status'], 'unknown')
        self.assertEqual(self.run_image_cli('status', TEST_IMAGE_JOB_ID), (0, submitted_result))
        with self.assertRaisesRegex(ValueError, '재제출'):
            self.run_image_cli(*submit_arguments)
        self.network_call.assert_called_once()

    def test_text_only_submit_sends_a_single_generation(self):
        raw_image = self.reference_path.read_bytes()
        response_body = json.dumps({'data': [{'b64_json': base64.b64encode(raw_image).decode('ascii')}]}).encode()
        self.network_call.return_value = io.BytesIO(response_body)
        generate_arguments = ('generate', TEST_IMAGE_JOB_ID, '--prompt-file', str(self.prompt_path))
        _, prepared_request = self.run_image_cli(*generate_arguments)
        exit_code, submitted_result = self.run_image_cli(
            *generate_arguments, '--submit', '--expect-plan-sha256', prepared_request['plan_sha256'],
        )
        self.assertEqual(exit_code, 0)
        self.assertEqual(submitted_result['status'], 'completed')
        request_value = self.network_call.call_args.args[0]
        self.assertTrue(request_value.full_url.endswith('/images/generations'))
        self.assertEqual(json.loads(request_value.data)['n'], 1)
        self.network_call.assert_called_once()

    def test_missing_plan_digest_never_reserves_or_sends(self):
        with self.assertRaisesRegex(ValueError, '--expect-plan-sha256'):
            self.run_image_cli(*self.generate_arguments(), '--submit')
        self.assertFalse(self.jobs_path.exists())
        self.key_reader.assert_not_called()
        self.network_call.assert_not_called()

    def test_http_cannot_resolve_paid_host_operation(self):
        with self.assertRaisesRegex(ValueError, '호스트 CLI'):
            resolve_management_command('openai-image', 'generate', {'job_id': TEST_IMAGE_JOB_ID, 'submit': True})
        self.network_call.assert_not_called()
