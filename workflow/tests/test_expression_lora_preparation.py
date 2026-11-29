"""폐기된 표정 LoRA의 모델 관리 차단 계약."""
import unittest

from workflow.common.management_gateway import resolve_management_command


class ExpressionLoraPreparationTests(unittest.TestCase):
    def test_gateway_and_model_catalog_contract(self):
        from workflow.common.model_management_catalog import MODEL_PREPARATION_SERVICES
        self.assertIn(('Qwen 2.1 표정 LoRA', 'expression-lora'), MODEL_PREPARATION_SERVICES)
        with self.assertRaisesRegex(ValueError, '라이선스'):
            resolve_management_command('expression-lora', 'prepare', {'action': 'prepare'})
        with self.assertRaises(ValueError):
            resolve_management_command('expression-lora', 'prepare', {'action': 'prepare', 'path': '/tmp/other'})
