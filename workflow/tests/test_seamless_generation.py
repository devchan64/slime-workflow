"""연결 타일 입력 복원과 폐기된 작업 이력 검증."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch


class SeamlessGenerationTests(unittest.TestCase):
    def test_retired_manager_rejects_new_generation(self):
        from workflow.domains.image.seamless_generation import SeamlessGenerationManager
        with self.assertRaisesRegex(ValueError, '폐기'):
            SeamlessGenerationManager().validate_generation_request({'action': 'generate', 'prompt': 'test'})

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



    def test_saved_legacy_execution_command_is_rejected(self):
        from workflow.domains.image.seamless_generation import SeamlessGenerationManager
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_job_path = Path(current_directory_name)
            (current_job_path / 'request.json').write_text(json.dumps({'seamless_tile': {'schema_version': 2}}))
            (current_job_path / 'gpu-command.json').write_text(json.dumps({'command': ['python', '/old/run_qwen_2511_three_reference.py'], 'service': 'image'}))
            with self.assertRaisesRegex(ValueError, '실행 명령.*Qwen 2.1'):
                SeamlessGenerationManager().validate_generation_resume(current_job_path)
