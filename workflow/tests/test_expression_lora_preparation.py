"""폐기된 표정 LoRA의 모델 관리 차단 계약."""
import unittest

from workflow.common.management_gateway import resolve_management_command


class ExpressionLoraPreparationTests(unittest.TestCase):
    def test_status_remains_available_without_starting_preparation(self):
        from unittest.mock import patch
        from workflow.common.management_gateway import execute_management_command
        with patch('workflow.common.model_prepare_process.inspect_registered_preparation', return_value='idle'), \
             patch('workflow.domains.image.expression_generation.validate_expression_adapter'), \
             patch('workflow.common.model_prepare_process.start_registered_preparation') as start, \
             patch('workflow.common.management_transport.send_management_json_response') as send:
            execute_management_command('expression-lora', 'model-status', {}, gateway_request_handler=object())
            self.assertTrue(send.call_args.args[2]['ready'])
            with self.assertRaisesRegex(ValueError, '라이선스'):
                execute_management_command('expression-lora', 'prepare', {'action': 'prepare'}, gateway_request_handler=object())
            start.assert_not_called()

    def test_gateway_and_model_catalog_contract(self):
        from workflow.common.model_management_catalog import MODEL_PREPARATION_SERVICES
        self.assertIn(('Qwen 2.1 표정 LoRA', 'expression-lora'), MODEL_PREPARATION_SERVICES)
        with self.assertRaisesRegex(ValueError, '라이선스'):
            resolve_management_command('expression-lora', 'prepare', {'action': 'prepare'})
        with self.assertRaises(ValueError):
            resolve_management_command('expression-lora', 'prepare', {'action': 'prepare', 'path': '/tmp/other'})
