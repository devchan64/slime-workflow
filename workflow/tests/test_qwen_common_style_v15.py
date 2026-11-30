"""과거 Qwen·표정 요청의 저장 화풍과 참조 검증."""
import base64
import io
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from workflow.domains.image.qwen_21_generation import verify_qwen_saved_request
from workflow.domains.image.three_reference_generation import save_three_reference_inputs
from workflow.domains.image.expression_generation import load_expression_configuration, verify_expression_saved_request
from workflow.tests.test_expression_generation import make_historical_expression_request
from workflow.tests.qwen_legacy_fixtures import make_styled_request


class CommonStyleV15Tests(unittest.TestCase):
    def setUp(self):
        self.request_values = {'action': 'generate', 'prompt': 'A small tree.', 'images': [], 'width': 768, 'height': 768, 'steps': 40, 'seed': 10107}


    def test_saved_new_and_legacy_requests_validate_without_current_style(self):
        from workflow.domains.image.qwen_21_generation import validate_qwen_plain_request
        from unittest.mock import patch
        from generators.image.qwen_21_prompt_options import load_qwen_prompt_options
        current_old_options = {**load_qwen_prompt_options(), 'style_source': 'prompts/art-style.yaml#slime_painterly_diorama_v1', 'common_style': 'Hand-painted game illustration, soft shading, clear materials, moderate detail.'}
        with patch('generators.image.qwen_21_prompt_options.load_qwen_prompt_options', return_value=current_old_options):
            current_legacy = validate_qwen_plain_request({**self.request_values, 'common_style': True})
        current_new = make_styled_request(self.request_values)
        current_alpha = make_styled_request({**self.request_values, 'transparent_background': True})
        for current_request in (current_legacy, current_new, current_alpha):
            with tempfile.TemporaryDirectory() as current_directory:
                current_root = Path(current_directory)
                current_saved = {**current_request, **save_three_reference_inputs(current_root, current_request)}
                current_saved.pop('images')
                with patch('generators.image.common_art_style.load_common_style_record', side_effect=AssertionError('current style read')):
                    verify_qwen_saved_request(current_root, current_saved)
                if 'common_style_v1' in current_saved:
                    current_saved['common_style_v1']['sha256'] = '0' * 64
                    with self.assertRaises(ValueError):
                        verify_qwen_saved_request(current_root, current_saved)

    def test_saved_expression_references_are_verified(self):
        current_buffer = io.BytesIO()
        Image.new('RGB', (512, 512), 'white').save(current_buffer, format='PNG')
        current_reference = base64.b64encode(current_buffer.getvalue()).decode()
        for current_expression in load_expression_configuration()['expressions']:
            current_request = {**self.request_values, 'prompt': current_expression['id'], 'images': [current_reference]}
            current_result = make_historical_expression_request(current_request)
            self.assertLess(len(current_result['prompt'].split()), 100)
            with tempfile.TemporaryDirectory() as current_directory:
                current_root = Path(current_directory)
                current_saved = {**current_result, **save_three_reference_inputs(current_root, current_result)}
                current_saved.pop('images')
                verify_expression_saved_request(current_root, current_saved)


if __name__ == '__main__':
    unittest.main()
