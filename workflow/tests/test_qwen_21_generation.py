"""2.1 입력 원문·참조 10장·기록 검증·CLI 계약 회귀 검사."""
import base64
import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image

from workflow.domains.image.qwen_21_generation import validate_qwen_plain_request, verify_qwen_saved_request, QwenPlainGenerationManager
from workflow.domains.image.three_reference_generation import save_three_reference_inputs, validate_three_reference_request
from workflow.common.management_gateway import execute_gateway_arguments


class QwenPlainGenerationTests(unittest.TestCase):
    def test_retired_runtime_rejects_inference_and_download(self):
        from generators.image.qwen_21_runtime import download_qwen_model_assets, execute_qwen_reference_generation
        with self.assertRaisesRegex(RuntimeError, '라이선스'):
            execute_qwen_reference_generation(None, None, None)
        with self.assertRaisesRegex(RuntimeError, '라이선스'):
            download_qwen_model_assets()
        from workflow.domains.image.expression_generation import download_expression_adapter
        with self.assertRaisesRegex(RuntimeError, '라이선스'):
            download_expression_adapter()

    def test_retired_qwen_worker_refuses_execution(self):
        from generators.image.run_qwen_21_reference import execute_qwen_reference_worker
        with self.assertRaisesRegex(RuntimeError, '폐기'):
            execute_qwen_reference_worker()

    def create_reference_request(self, reference_image_count=0):
        current_image_buffer = io.BytesIO()
        Image.new('RGB', (16, 16), 'red').save(current_image_buffer, format='PNG')
        return {'action':'generate','prompt':'  붉은 사과.\n흰 배경.  ','images':[base64.b64encode(current_image_buffer.getvalue()).decode()]*reference_image_count,
            'width':512,'height':512,'steps':40,'seed':10107}


    def test_reference_resolution_validation_and_saved_resume(self):
        for selected_resolution_value in (992, 1024, 1056):
            current_request_record = validate_qwen_plain_request({**self.create_reference_request(1), 'reference_resolution': selected_resolution_value})
            with tempfile.TemporaryDirectory() as current_directory_name:
                current_job_root = Path(current_directory_name)
                saved_request_record = {**current_request_record, **save_three_reference_inputs(current_job_root, current_request_record)}
                saved_request_record.pop('images')
                verify_qwen_saved_request(current_job_root, saved_request_record)
                self.assertEqual(saved_request_record['qwen21']['reference_resolution'], selected_resolution_value)
        for invalid_resolution_value in (True, None, 1000, '1024'):
            with self.assertRaises(ValueError):
                validate_qwen_plain_request({**self.create_reference_request(1), 'reference_resolution': invalid_resolution_value})
        with self.assertRaises(ValueError):
            validate_qwen_plain_request({**self.create_reference_request(), 'reference_resolution': 992})
        self.assertNotIn('reference_resolution', validate_qwen_plain_request(self.create_reference_request())['qwen21'])

    def test_reference_resolution_keeps_safe_memory_floor(self):
        from workflow.common.gpu_memory_history import estimate_required_memory, identify_execution_command
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_job_root = Path(current_directory_name)
            current_request_record = validate_qwen_plain_request({**self.create_reference_request(1), 'reference_resolution': 1056})
            (current_job_root / 'request.json').write_text(json.dumps(current_request_record))
            current_identity_name = identify_execution_command(['python', 'run_qwen_21_reference.py'], current_job_root)
            with patch('workflow.common.gpu_memory_history.load_recent_observations', return_value=[]):
                current_memory_estimate = estimate_required_memory('image', 6144, current_identity_name)
            self.assertEqual(current_memory_estimate['required_memory_mib'], 65536)
            self.assertIn('reference-resolution=1056', current_identity_name)

    def test_vae_diagnostic_is_explicit_and_survives_resume(self):
        current_request_record = validate_qwen_plain_request({**self.create_reference_request(1), 'reference_resolution': 1024, 'vae_roundtrip_diagnostic': True})
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_job_root = Path(current_directory_name)
            saved_request_record = {**current_request_record, **save_three_reference_inputs(current_job_root, current_request_record)}
            saved_request_record.pop('images')
            verify_qwen_saved_request(current_job_root, saved_request_record)
            self.assertIs(saved_request_record['qwen21']['vae_roundtrip_diagnostic'], True)
        for current_image_count, current_diagnostic_value in ((0, True), (2, True), (1, False), (1, 1)):
            with self.assertRaises(ValueError):
                validate_qwen_plain_request({**self.create_reference_request(current_image_count), 'vae_roundtrip_diagnostic': current_diagnostic_value})



    def test_small_output_resolution_boundary(self):
        from workflow.domains.image.three_reference_generation import validate_three_reference_request
        current_request_record = self.create_reference_request()
        current_request_record.update(width=256,height=256)
        self.assertEqual(validate_qwen_plain_request(current_request_record)['width'],256)
        with self.assertRaises(ValueError):
            validate_three_reference_request({**current_request_record,'steps':4})
        for invalid_output_size in (240,257):
            with self.assertRaises(ValueError):
                validate_qwen_plain_request({**current_request_record,'width':invalid_output_size})

    def test_transparent_reference_service_and_resume(self):
        current_reference_image = Image.new('RGBA', (3, 1), (255, 0, 0, 0))
        current_reference_image.putpixel((1, 0), (255, 0, 0, 128))
        current_reference_image.putpixel((2, 0), (255, 0, 0, 255))
        current_image_buffer = io.BytesIO()
        current_reference_image.save(current_image_buffer, format='PNG')
        current_request_record = self.create_reference_request()
        current_request_record['images'] = [base64.b64encode(current_image_buffer.getvalue()).decode()]
        validated_request_record = validate_qwen_plain_request(current_request_record)
        normalized_reference_bytes = base64.b64decode(validated_request_record['images'][0])
        with Image.open(io.BytesIO(normalized_reference_bytes)) as normalized_reference_image:
            self.assertEqual(normalized_reference_image.mode, 'RGB')
            self.assertEqual(list(normalized_reference_image.getdata()), [(255,255,255),(255,127,127),(255,0,0)])
        self.assertEqual(current_reference_image.getpixel((0,0)), (255,0,0,0))
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            current_job_root = Path(temporary_directory_name)
            saved_request_record = {**validated_request_record, **save_three_reference_inputs(current_job_root, validated_request_record)}
            saved_request_record.pop('images')
            verify_qwen_saved_request(current_job_root, saved_request_record)

    def test_selectable_inference_steps(self):
        for selected_step_count in (20, 30, 40, 50):
            current_request_record = self.create_reference_request()
            current_request_record['steps'] = selected_step_count
            self.assertEqual(validate_qwen_plain_request(current_request_record)['steps'], selected_step_count)
        for selected_step_count in (0, 10, 60):
            with self.assertRaises(ValueError):
                validate_qwen_plain_request({**self.create_reference_request(), 'steps': selected_step_count})

    def test_original_prompt_is_unchanged(self):
        current_request_record = self.create_reference_request()
        validated_request_record = validate_qwen_plain_request(current_request_record)
        self.assertEqual(validated_request_record['prompt'], current_request_record['prompt'])
        self.assertEqual(validated_request_record['qwen21']['additional_prompt'], '')
        self.assertEqual(validated_request_record['qwen21']['prompt_sha256'],hashlib.sha256(current_request_record['prompt'].encode()).hexdigest())
        self.assertEqual(validated_request_record['images'], [])

    def test_ten_references_and_invalid_inputs(self):
        self.assertEqual(len(validate_qwen_plain_request(self.create_reference_request(10))['images']),10)
        for invalid_request_record in (self.create_reference_request(11), {**self.create_reference_request(),'steps':4}, {**self.create_reference_request(),'prompt':'word '*100}, {**self.create_reference_request(),'model':'other'}):
            with self.assertRaises(ValueError):
                validate_qwen_plain_request(invalid_request_record)
        with self.assertRaises(ValueError):
            validate_three_reference_request({**self.create_reference_request(4),'steps':4})

    def test_snapshot_ten_resume_and_prompt_tampering(self):
        current_request_record = validate_qwen_plain_request(self.create_reference_request(10))
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            current_job_root = Path(temporary_directory_name)
            saved_request_record = {**current_request_record, **save_three_reference_inputs(current_job_root,current_request_record)}
            saved_request_record.pop('images')
            self.assertTrue((current_job_root/'reference-10.png').is_file())
            verify_qwen_saved_request(current_job_root,saved_request_record)
            saved_request_record['prompt'] += ' 변경'
            with self.assertRaises(ValueError):
                verify_qwen_saved_request(current_job_root,saved_request_record)

    @patch('workflow.common.management_gateway.ARCHIVED_QWEN_IMAGE_SERVICES', frozenset())
    def test_cli_raw_prompt_and_ten_references(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            current_reference_path = Path(temporary_directory_name)/'input.png'
            current_reference_path.write_bytes(base64.b64decode(self.create_reference_request(1)['images'][0]))
            current_prompt_text = self.create_reference_request()['prompt']
            current_command_values=['generate','--prompt',current_prompt_text,'--detach']
            for current_reference_index in range(10):
                current_command_values += ['--reference',str(current_reference_path)]
            with patch('workflow.common.management_gateway.call_management_api',return_value={'id':'test'}) as gateway_call_mock, contextlib.redirect_stdout(io.StringIO()):
                execute_gateway_arguments('qwen-21',current_command_values)
            current_payload_record=gateway_call_mock.call_args.args[2]
            self.assertEqual(current_payload_record['prompt'],current_prompt_text)
            self.assertEqual(current_payload_record['steps'],40)
            self.assertEqual(len(current_payload_record['images']),10)
            validate_qwen_plain_request(current_payload_record)

    def test_history_and_runner_are_separate(self):
        current_service_manager=QwenPlainGenerationManager()
        self.assertEqual(current_service_manager.history_storage_path().name,'qwen-21')
        self.assertEqual(current_service_manager.job_storage_root.name,'qwen-image-21')
        self.assertTrue(current_service_manager.select_generation_runner().endswith('run_qwen_21_reference.py'))

    def test_prompt_options_and_saved_replay(self):
        current_request_record = validate_qwen_plain_request({**self.create_reference_request(), 'common_style': True, 'transparent_background': True})
        self.assertIn('fine warm brown outlines', current_request_record['prompt'])
        self.assertIn('Refined 2D fantasy game illustration', current_request_record['prompt'])
        self.assertIn('This is an RGBA image with transparency.', current_request_record['prompt'])
        self.assertLess(current_request_record['qwen21']['prompt_word_count'], 100)
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_job_root = Path(current_directory_name)
            current_saved_record = {**current_request_record, **save_three_reference_inputs(current_job_root, current_request_record)}
            current_saved_record.pop('images')
            with patch('generators.image.qwen_21_prompt_options.load_qwen_prompt_options', side_effect=AssertionError('현재 설정을 다시 읽으면 안 됨')):
                verify_qwen_saved_request(current_job_root, current_saved_record)
            current_saved_record['qwen21']['prompt_options']['transparent_background'] = False
            with self.assertRaises(ValueError):
                verify_qwen_saved_request(current_job_root, current_saved_record)
        for current_invalid_options in ({'common_style': 'true'}, {'transparent_background': 1}, {'common_style': True, 'prompt': 'word '*99}):
            with self.assertRaises(ValueError):
                validate_qwen_plain_request({**self.create_reference_request(), **current_invalid_options})

    def test_cli_prompt_options(self):
        with patch('workflow.common.management_gateway.execute_management_command', return_value={'id':'test'}) as current_gateway_mock, contextlib.redirect_stdout(io.StringIO()):
            execute_gateway_arguments('qwen-21',['generate','--detach','--prompt','One tree.','--transparent-background'])
        current_payload_record = current_gateway_mock.call_args.args[2]
        self.assertNotIn('common_style', current_payload_record)
        self.assertTrue(current_payload_record['transparent_background'])
        self.assertIn('This is an RGBA image with transparency.',validate_qwen_plain_request(current_payload_record)['prompt'])
