import unittest
import io
import json
from types import SimpleNamespace

from workflow.common.management_gateway import (
    ARCHIVED_QWEN_IMAGE_SERVICES,
    ManagementCommandGateway,
    resolve_management_command,
)


class QwenArchivePolicyTests(unittest.TestCase):
    def test_retired_2511_model_status_reports_retirement(self):
        from workflow.domains.image.image_generation import ImageGenerationManager
        from workflow.tests.test_image_generation import ImageGenerationTests
        manager = ImageGenerationManager(three_reference_mode=True)
        handler = ImageGenerationTests().make_http_handler(manager.route_prefix_value + '/model-status')
        self.assertTrue(manager.handle_image_request(handler))
        status = json.loads(handler.wfile.getvalue())
        self.assertFalse(status['ready'])
        self.assertIn('폐기', status['message'])

    def test_archived_model_status_does_not_probe_runtime(self):
        from unittest.mock import patch
        from workflow.domains.image.qwen_21_generation import QwenPlainGenerationManager
        from workflow.domains.image.qwen_circular_generation import QwenCircularGenerationManager
        from workflow.domains.image.expression_generation import ExpressionGenerationManager
        from workflow.domains.image.seamless_generation import SeamlessGenerationManager
        from workflow.tests.test_image_generation import ImageGenerationTests
        for manager_type in (QwenPlainGenerationManager, QwenCircularGenerationManager, ExpressionGenerationManager, SeamlessGenerationManager):
            manager = manager_type()
            handler = ImageGenerationTests().make_http_handler(manager.route_prefix_value + '/model-status')
            with self.subTest(manager=manager_type.__name__), patch.object(manager, 'validate_generation_runtime') as validate:
                self.assertTrue(manager.handle_image_request(handler))
                self.assertEqual(handler.status, 200)
                status = json.loads(handler.wfile.getvalue())
                self.assertFalse(status['ready'])
                self.assertIn('폐기', status['message'])
                validate.assert_not_called()

    def test_archived_managers_reject_runtime_before_model_checks(self):
        from unittest.mock import patch
        from workflow.domains.image.qwen_21_generation import QwenPlainGenerationManager
        from workflow.domains.image.qwen_circular_generation import QwenCircularGenerationManager
        from workflow.domains.image.expression_generation import ExpressionGenerationManager
        from workflow.domains.image.seamless_generation import SeamlessGenerationManager
        with patch('workflow.domains.image.image_generation.validate_image_runtime') as validate_runtime:
            for manager_type in (QwenPlainGenerationManager, QwenCircularGenerationManager, ExpressionGenerationManager, SeamlessGenerationManager):
                with self.subTest(manager=manager_type.__name__), self.assertRaisesRegex(ValueError, '폐기'):
                    manager_type().validate_generation_runtime({})
            validate_runtime.assert_not_called()

    def test_retired_prop_status_and_prepare_are_safe(self):
        from unittest.mock import patch
        from workflow.domains.image.prop_generation import PropGenerationManager
        manager = PropGenerationManager()
        handler = SimpleNamespace(command='GET', path='/prop-generator/model-status', management_command_payload={})
        with patch('workflow.domains.image.prop_generation.send_management_json_response') as send:
            self.assertTrue(manager.handle_image_request(handler))
        status = send.call_args.args[2]
        self.assertFalse(status['ready'])
        self.assertFalse(status['generation_ready'])
        self.assertIn('폐기', status['message'])
        del handler.management_command_payload
        with patch('workflow.domains.image.prop_generation.send_management_json_response') as send:
            self.assertTrue(manager.handle_image_request(handler))
        self.assertFalse(send.call_args.args[2]['ready'])
        handler = SimpleNamespace(command='POST', path='/prop-generator/jobs', management_command_payload={'action': 'prepare'})
        with self.assertRaisesRegex(ValueError, '폐기'):
            manager.handle_image_request(handler)
        with self.assertRaisesRegex(ValueError, '폐기'):
            manager.validate_generation_runtime()

    def test_retired_prop_history_remains_readable(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from workflow.domains.image.prop_generation import PropGenerationManager
        identifier = '2026-10-01_00-00-00-12345678'
        with TemporaryDirectory() as directory:
            root = Path(directory)
            job = root / 'jobs' / identifier
            job.mkdir(parents=True)
            (job / 'request.json').write_text(json.dumps({'action': 'generate', 'prompt': 'old'}))
            (job / 'status.json').write_text(json.dumps({'status': 'completed'}))
            manager = PropGenerationManager()
            with patch.object(manager, 'job_storage_root', root / 'jobs'), patch.object(manager, 'history_storage_path', return_value=root / 'history'):
                records = manager.list_generation_history()
            self.assertEqual([record['id'] for record in records], [identifier])
            self.assertEqual(records[0]['request']['prompt'], 'old')

    def test_archived_services_reject_new_or_restarted_work(self):
        for current_service_name in ARCHIVED_QWEN_IMAGE_SERVICES:
            for current_operation_name in ('generate', 'resume', 'prioritize', 'prepare'):
                with self.subTest(service=current_service_name, operation=current_operation_name):
                    with self.assertRaisesRegex(ValueError, '폐기'):
                        resolve_management_command(current_service_name, current_operation_name, {})

    def test_archived_services_keep_history_and_status_access(self):
        for current_service_name in ARCHIVED_QWEN_IMAGE_SERVICES:
            for current_operation_name in ('history', 'active', 'model-status'):
                with self.subTest(service=current_service_name, operation=current_operation_name):
                    current_method_name, current_route_path = resolve_management_command(
                        current_service_name, current_operation_name, {})
                    self.assertEqual(current_method_name, 'GET')
                    self.assertTrue(current_route_path.startswith('/'))

    def test_unrelated_generation_remains_available(self):
        self.assertEqual(resolve_management_command('kimodo', 'generate', {})[0], 'POST')

    def test_expression_adapter_download_is_retired(self):
        with self.assertRaisesRegex(ValueError, '라이선스'):
            resolve_management_command('expression-lora', 'prepare', {'action': 'prepare'})

    def test_legacy_and_enveloped_requests_cannot_start_archived_work(self):
        current_service_calls = []
        current_gateway_value = ManagementCommandGateway({'qwen-21': lambda current_handler: current_service_calls.append(current_handler)})
        for current_path_name, current_body_record in (
            ('/image-generation-21/jobs', {'action': 'generate'}),
            ('/management/command', {'service': 'qwen-21', 'command': 'generate', 'payload': {'action': 'generate'}}),
        ):
            current_body_bytes = json.dumps(current_body_record).encode()
            current_handler = SimpleNamespace(path=current_path_name, command='POST',
                headers={'Host': '127.0.0.1:8770', 'Origin': 'http://127.0.0.1:8770', 'Content-Type': 'application/json', 'Content-Length': str(len(current_body_bytes))},
                server=SimpleNamespace(server_port=8770), rfile=io.BytesIO(current_body_bytes), wfile=io.BytesIO(), responses=[])
            current_handler.send_response = current_handler.responses.append
            current_handler.send_header = lambda *current_values: None
            current_handler.end_headers = lambda: None
            current_gateway_value.handle(current_handler)
            self.assertEqual(current_handler.responses, [400])
            self.assertIn('폐기', json.loads(current_handler.wfile.getvalue())['error'])
        self.assertEqual(current_service_calls, [])


if __name__ == '__main__':
    unittest.main()
