"""연결 타일 입력·중앙 픽셀 보존·CLI 계약 회귀 검사."""
import base64
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from PIL import Image
from workflow.domains.image.seamless_generation import validate_seamless_request
from workflow.common.management_gateway import execute_gateway_arguments


class SeamlessGenerationTests(unittest.TestCase):
    def test_current_flux_seamless_saved_input_rejects_tampering(self):
        from workflow.domains.image.flux_image_generation import FluxImageGenerationManager
        from workflow.domains.image.flux_input_restore import restore_flux_image_inputs
        from workflow.domains.image.three_reference_generation import save_three_reference_inputs
        from workflow.common.reference_restore import HistoryInputError
        identifier='2026-11-18_00-00-00-12345678'
        payload={'action':'generate','prompt':'Grass field','width':512,'height':512,'steps':16,'seed':42,'images':[],'tag':'검증'}
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);job=root/identifier;job.mkdir()
            saved=save_three_reference_inputs(job,FluxImageGenerationManager('flux-seamless').validate_generation_request(payload))
            restored=restore_flux_image_inputs({'id':identifier,'request':saved},'flux-seamless',root)
            self.assertEqual((restored[0],restored[5],restored[6]),('Grass field',16,42))
            for change in ({'seed':-1},{'seed':True},{'steps':4},{'user_prompt':''}):
                with self.subTest(change=change),self.assertRaises(HistoryInputError):
                    restore_flux_image_inputs({'id':identifier,'request':{**saved,**change}},'flux-seamless',root)

    def test_archived_seamless_result_is_observed_without_modification(self):
        from types import SimpleNamespace
        from workflow.domains.hermes_agent.image_source_operations import read_hermes_image_source_job
        identifier='2026-11-18_00-00-00-12345678'
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);job=root/identifier;job.mkdir();(job/'status.json').write_text('{"status":"completed"}')
            result=job/'result.png';result.write_bytes(b'fixture')
            with patch('workflow.domains.hermes_agent.image_source_operations.make_image_source_manager',return_value=SimpleNamespace(job_storage_root=root)):
                observed=read_hermes_image_source_job('seamless-tile',identifier)
                self.assertEqual(observed['result_status'],'available');self.assertTrue(observed['image'].endswith('/'+identifier+'/result.png'))
                result.unlink();self.assertEqual(read_hermes_image_source_job('seamless-tile',identifier)['result_status'],'unavailable')
                self.assertEqual(json.loads((job/'status.json').read_text())['status'],'completed')


    def test_model_routing_preserves_history(self):
        from workflow.domains.image.seamless_generation import SeamlessGenerationManager
        current_manager_value = SeamlessGenerationManager()
        self.assertTrue(current_manager_value.select_generation_runner().endswith('run_qwen_21_reference.py'))
        with self.assertRaisesRegex(ValueError, '2511.*재개할 수 없습니다'):
            current_manager_value.select_generation_runner({'seamless_tile': {'schema_version': 1}})
        for rejected_step_count in (4, 30, True):
            with self.assertRaises(ValueError):
                validate_seamless_request({**self.create_tile_request(), 'steps': rejected_step_count})

    def test_saved_legacy_execution_command_is_rejected(self):
        from workflow.domains.image.seamless_generation import SeamlessGenerationManager
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_job_path = Path(current_directory_name)
            (current_job_path / 'request.json').write_text(json.dumps({'seamless_tile': {'schema_version': 2}}))
            (current_job_path / 'gpu-command.json').write_text(json.dumps({'command': ['python', '/old/run_qwen_2511_three_reference.py'], 'service': 'image'}))
            with self.assertRaisesRegex(ValueError, '실행 명령.*Qwen 2.1'):
                SeamlessGenerationManager().validate_generation_resume(current_job_path)

    def create_tile_request(self, source_image_size=(256,256)):
        source_image_buffer = io.BytesIO()
        Image.new('RGB', source_image_size, 'green').save(source_image_buffer, format='PNG')
        return {'action':'generate','prompt':'잔디밭','images':[base64.b64encode(source_image_buffer.getvalue()).decode()], 'width':768,'height':768,'steps':40,'seed':10107}

    def test_reject_invalid_inputs(self):
        for request_record_value in (self.create_tile_request((256,128)), {**self.create_tile_request(),'images':['bad']}, {**self.create_tile_request(),'width':512}, {**self.create_tile_request(),'prompt':'grass '*100}):
            with self.assertRaises(ValueError):
                validate_seamless_request(request_record_value)


    @patch('workflow.common.management_gateway.ARCHIVED_QWEN_IMAGE_SERVICES', frozenset())
    def test_cli_uses_same_request_contract(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            reference_image_path = Path(temporary_directory_name)/'tile.png'
            reference_image_path.write_bytes(base64.b64decode(self.create_tile_request()['images'][0]))
            with patch('workflow.common.management_gateway.call_management_api',return_value={'id':'test'}) as gateway_call_mock, contextlib.redirect_stdout(io.StringIO()):
                execute_gateway_arguments('seamless-tile',['generate','--prompt','잔디밭','--reference',str(reference_image_path),'--detach'])
            current_request_record = gateway_call_mock.call_args.args[2]
            self.assertEqual(current_request_record['width'],768)
            self.assertIn('seamless_tile',validate_seamless_request(current_request_record))
