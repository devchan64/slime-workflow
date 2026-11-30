"""통합 CLI의 Qwen 요청을 GUI API 계약과 비교한다."""
import contextlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import sys
import unittest
from unittest.mock import patch

COMMAND_MODULE_PATH = Path(__file__).resolve().parents[1]/'common/management_gateway.py'
sys.path.insert(0,str(COMMAND_MODULE_PATH.parents[1]))
COMMAND_MODULE_SPEC = importlib.util.spec_from_file_location('review.management_gateway',COMMAND_MODULE_PATH)
COMMAND_MODULE_VALUE = importlib.util.module_from_spec(COMMAND_MODULE_SPEC)
COMMAND_MODULE_SPEC.loader.exec_module(COMMAND_MODULE_VALUE)


class QwenCommandsTest(unittest.TestCase):

    def test_prompt_options_reject_duplicate_configuration_keys(self):
        from generators.image.qwen_21_prompt_options import load_qwen_prompt_options, compose_qwen_option_prompt
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_config_path = Path(current_directory_name)/'options.yaml'
            current_config_path.write_text('style_source: source\ncommon_style: first\ncommon_style: second\ntransparent_background: alpha\n')
            with patch('generators.image.qwen_21_prompt_options.QWEN_PROMPT_OPTIONS_PATH',current_config_path):
                with self.assertRaisesRegex(ValueError,'중복 키: common_style'):
                    load_qwen_prompt_options()
        current_final_text,current_added_text = compose_qwen_option_prompt('figure',True,True)
        self.assertTrue(current_final_text.startswith('This is an RGBA image with transparency. Refined 2D fantasy'))
        self.assertTrue(current_final_text.endswith('figure The image has alpha channel and the background is transparent.'))

    def test_optional_prompt_composition_order(self):
        from generators.image.qwen_21_prompt_options import compose_qwen_option_prompt, load_qwen_prompt_options
        current_option_record = load_qwen_prompt_options()
        for current_style_enabled in (False, True):
            for current_alpha_enabled in (False, True):
                current_final_text, current_added_text = compose_qwen_option_prompt('One cart.', current_style_enabled, current_alpha_enabled)
                current_expected_parts = ([current_option_record['transparent_background']] if current_alpha_enabled else [])
                current_expected_parts += [current_option_record['common_style']] if current_style_enabled else []
                current_expected_parts += ['One cart.']
                current_expected_parts += [current_option_record['transparent_background_suffix']] if current_alpha_enabled else []
                self.assertEqual(current_final_text, ' '.join(current_expected_parts))
                self.assertEqual(len(current_final_text.split()), 2 + len(current_added_text.split()))


    def test_retired_worker_rejects_before_accessing_job_files(self):
        from generators.image.run_qwen_21_reference import execute_qwen_reference_worker
        with self.assertRaisesRegex(RuntimeError, '폐기'):
            execute_qwen_reference_worker()

    def test_retired_qwen_services_reject_generation_before_network(self):
        with patch.object(COMMAND_MODULE_VALUE, 'call_management_api') as api_mock:
            for service in ('qwen-21', 'qwen-21-circular', 'billboard-generator'):
                with self.subTest(service=service), self.assertRaisesRegex(ValueError, '폐기'):
                    COMMAND_MODULE_VALUE.execute_gateway_arguments(service, ['generate', '--prompt', 'test', '--detach'])
            api_mock.assert_not_called()

    def test_retired_generation_route_is_rejected(self):
        with patch.object(COMMAND_MODULE_VALUE, 'call_management_api') as current_api_mock:
            with self.assertRaises((ValueError, SystemExit)):
                COMMAND_MODULE_VALUE.execute_gateway_arguments('qwen-2512', ['generate', '--prompt', 'test'])
            current_api_mock.assert_not_called()



    def test_help_does_not_connect(self):
        with patch.object(COMMAND_MODULE_VALUE,'call_management_api') as api_call_handle, contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as exit_context_value:
                COMMAND_MODULE_VALUE.execute_gateway_arguments('qwen-2511',['generate','--help'])
            self.assertEqual(exit_context_value.exception.code,0)
            api_call_handle.assert_not_called()

    def test_invalid_id_does_not_connect(self):
        with patch.object(COMMAND_MODULE_VALUE,'call_management_api') as api_call_handle:
            with self.assertRaises(ValueError):
                COMMAND_MODULE_VALUE.execute_gateway_arguments('qwen-2511',['status','../../etc/passwd'])
            api_call_handle.assert_not_called()


if __name__=='__main__':
    unittest.main()
