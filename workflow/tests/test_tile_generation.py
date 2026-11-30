"""폐기된 타일 생성기의 이력 보존 및 등록 해제 검증."""
import unittest
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
from workflow.domains.tile.tile_generation import TileGenerationManager
from workflow.common import management_gateway

class TileGenerationTests(unittest.TestCase):
    def make_tile_request(self):return {'action':'generate','user_prompt':'Red brick house.','steps':4,'seed':1,'width':512,'height':512}















    def test_tile_storage_uses_separate_history(self):
        image_manager_value=TileGenerationManager()
        self.assertEqual(image_manager_value.job_storage_root.name,'tile-map')
        self.assertEqual(image_manager_value.history_storage_path().name,'tile-map')
    def test_existing_job_directories_appear_in_history(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_root_path=Path(temporary_directory_name)
            job_root_path=temporary_root_path/'jobs'/'2026-09-26_12-00-00-abcdef12'
            job_root_path.mkdir(parents=True)
            (job_root_path/'request.json').write_text(json.dumps(self.make_tile_request()))
            (job_root_path/'status.json').write_text(json.dumps({'status':'completed'}))
            image_manager_value=TileGenerationManager()
            with patch.object(image_manager_value,'job_storage_root',temporary_root_path/'jobs'),patch.object(image_manager_value,'history_storage_path',return_value=temporary_root_path/'history'):
                history_record_values=image_manager_value.list_generation_history()
            self.assertEqual([record_value['id'] for record_value in history_record_values],['2026-09-26_12-00-00-abcdef12'])
            self.assertEqual(history_record_values[0]['status']['status'],'completed')
            with patch.object(image_manager_value,'job_storage_root',temporary_root_path/'jobs'),patch.object(image_manager_value,'history_storage_path',return_value=temporary_root_path/'history'):
                image_manager_value.reset_generation_history()
                self.assertEqual(image_manager_value.list_generation_history(),[])
                self.assertFalse(job_root_path.exists())
                self.assertEqual(image_manager_value.current_job_identifier,None)

    def test_individual_history_delete_removes_tile_job_and_result(self):
        with tempfile.TemporaryDirectory() as temporary_directory_name:
            temporary_root_path=Path(temporary_directory_name)
            generation_job_identifier='2026-09-26_12-00-00-abcdef12'
            job_root_path=temporary_root_path/'jobs'/generation_job_identifier
            job_root_path.mkdir(parents=True)
            (job_root_path/'request.json').write_text(json.dumps(self.make_tile_request()))
            (job_root_path/'status.json').write_text(json.dumps({'status':'completed'}))
            (job_root_path/'result.png').write_bytes(b'image')
            image_manager_value=TileGenerationManager()
            with patch.object(image_manager_value,'job_storage_root',temporary_root_path/'jobs'),patch.object(image_manager_value,'history_storage_path',return_value=temporary_root_path/'history'):
                result = image_manager_value.delete_generation_history(generation_job_identifier)
                self.assertEqual(result['deleted'], generation_job_identifier)
                self.assertEqual(result['deleted_jobs'], 1)
                self.assertFalse(result['files_preserved'])
                self.assertGreater(result['deleted_bytes'], 0)
                self.assertEqual(image_manager_value.list_generation_history(),[])
                self.assertFalse(job_root_path.exists())
            restarted_manager_value=TileGenerationManager()
            with patch.object(restarted_manager_value,'job_storage_root',temporary_root_path/'jobs'),patch.object(restarted_manager_value,'history_storage_path',return_value=temporary_root_path/'new-history'):
                self.assertEqual(restarted_manager_value.list_generation_history(),[])



    def test_retired_building_service_unregistered(self):
        self.assertNotIn('tile-map', management_gateway.MANAGEMENT_SERVICE_COMMANDS)
        self.assertNotIn('tile-map', management_gateway.MANAGEMENT_SERVICE_ROUTES)
        with self.assertRaisesRegex(ValueError, '폐기'):
            TileGenerationManager().validate_generation_request(self.make_tile_request())
