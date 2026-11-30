"""폐기된 바닥 타일의 이력·실행 차단·결과 처리를 검증한다."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from workflow.domains.tile.floor_generation import FloorGenerationManager
from workflow.common import management_gateway

class FloorGenerationTests(unittest.TestCase):

    def create_floor_request(self):
        return dict(action='generate',user_prompt='잔디밭',width=512,height=512,steps=4,seed=251204)
    def test_retired_legacy_resume_is_rejected(self):
        import io
        from workflow.tests.test_image_generation import ImageGenerationTests
        floor_service_value = FloorGenerationManager()
        prepared_request_value = {**self.create_floor_request(), 'references': [], 'reference_snapshots': []}
        with self.assertRaises(ValueError):
            management_gateway.resolve_management_command('floor-tile','prepare',{})
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_root_path = Path(temporary_directory_name)
            floor_service_value.job_storage_root = temporary_root_path
            selected_job_directory = temporary_root_path/'2026-10-02_00-00-00-1234abcd'
            selected_job_directory.mkdir()
            (selected_job_directory/'request.json').write_text(json.dumps(prepared_request_value))
            with self.assertRaisesRegex(ValueError, '폐기'):
                floor_service_value.validate_generation_resume(selected_job_directory)
            for legacy_request_record in ({'action':'generate'}, {'action':'generate','floor_separation':{'version':10}}):
                for saved_command_present in (False,True):
                    with self.subTest(legacy=legacy_request_record,command=saved_command_present):
                        (selected_job_directory/'request.json').write_text(json.dumps(legacy_request_record))
                        saved_command_path = selected_job_directory/'gpu-command.json'
                        if saved_command_present:
                            saved_command_path.write_text('{"command":["old-worker"]}')
                        else:
                            saved_command_path.unlink(missing_ok=True)
                        current_handler_value = ImageGenerationTests().make_http_handler('/floor-tile-generator/resume','POST')
                        current_request_bytes = json.dumps({'id':selected_job_directory.name}).encode()
                        current_handler_value.rfile = io.BytesIO(current_request_bytes)
                        current_handler_value.headers['Content-Length'] = str(len(current_request_bytes))
                        with patch('workflow.domains.image.image_generation.validate_image_runtime'), patch('workflow.domains.image.image_generation.resume_gpu_generation') as resume_process_mock:
                            floor_service_value.handle_image_request(current_handler_value)
                        self.assertEqual(current_handler_value.status,400)
                        resume_process_mock.assert_not_called()
                        self.assertIn('재개',json.loads(current_handler_value.wfile.getvalue())['error'])
                        status_record_value = floor_service_value.enrich_generation_status(selected_job_directory,{'status':'cancelled'})
                        self.assertFalse(status_record_value['resume_allowed'])


    def test_archived_floor_history_and_current_flux_menu_are_registered(self):
        from workflow.common.source_history_catalog import SOURCE_HISTORY_GENERATOR_SERVICES
        from workflow.common.management_catalog import REACT_REVIEW_PATHS
        self.assertIn('floor-tile',SOURCE_HISTORY_GENERATOR_SERVICES)
        self.assertIn('flux-seamless-generator',REACT_REVIEW_PATHS)
        with self.assertRaises(ValueError):FloorGenerationManager().validate_generation_request(self.create_floor_request())

    def test_shared_history_and_outputs(self):
        with tempfile.TemporaryDirectory() as temporary_directory_value:
            current_job_root = Path(temporary_directory_value)
            generation_job_identifier = '2026-09-30_00-00-00-12345678'
            selected_job_path = current_job_root/generation_job_identifier
            selected_job_path.mkdir()
            (selected_job_path/'request.json').write_text(json.dumps(self.create_floor_request()))
            (selected_job_path/'status.json').write_text('{"status":"completed"}')
            (selected_job_path/'square-crop.png').touch()
            floor_service_value = FloorGenerationManager()
            floor_service_value.job_storage_root = current_job_root
            with patch.object(floor_service_value,'history_storage_path',return_value=current_job_root/'history'):
                self.assertEqual(floor_service_value.list_generation_history()[0]['id'],generation_job_identifier)
                self.assertTrue(floor_service_value.enrich_generation_status(selected_job_path,{'status':'completed'})['rectified_image'].endswith('/square-crop.png'))
                floor_service_value.delete_generation_history(generation_job_identifier)
                self.assertEqual(floor_service_value.list_generation_history(),[])
                self.assertFalse(selected_job_path.exists())


    def test_retired_pipeline_cannot_start_generation(self):
        from workflow.domains.tile.floor_pipeline import execute_floor_pipeline
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as current_temp_directory:
            current_job_root = Path(current_temp_directory)
            current_request_record = {'floor_separation': {'version': 10}, 'action': 'generate', 'prompt': 'test', 'width': 768, 'height': 768, 'steps': 4, 'seed': 1}
            with self.assertRaisesRegex(ValueError, '폐기'):
                execute_floor_pipeline(current_job_root, current_request_record)
