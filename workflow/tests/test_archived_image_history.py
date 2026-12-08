import tempfile
import unittest
from pathlib import Path

from workflow.domains.image.flux_image_generation import FluxImageGenerationManager


class ArchivedImageHistoryTests(unittest.TestCase):
    def test_gpu_memory_identity_includes_image_settings(self):
        import json
        from workflow.common.gpu_memory_history import identify_execution_command
        with tempfile.TemporaryDirectory() as current_directory_name:
            current_job_root=Path(current_directory_name)
            (current_job_root/'request.json').write_text(json.dumps({'action':'generate','width':768,'height':1152,'steps':16,'references':['reference-1.png','reference-2.png']}))
            current_identity_text=identify_execution_command(['python','generators/image/run_flux_image.py'],current_job_root)
            self.assertIn('768x1152:steps=16:references=2',current_identity_text)
            self.assertIn('offload=none-flux-resident-v1',current_identity_text)

    def test_building_history_reads_completed_translation_from_job(self):
        import json
        from unittest.mock import patch
        from workflow.domains.image.image_generation import ImageGenerationManager
        with tempfile.TemporaryDirectory(dir=Path('.tmp/test')) as current_directory_name:
            current_job_root=Path(current_directory_name)
            current_identifier_value='2026-11-16_23-00-00-12345678'
            current_job_path=current_job_root/current_identifier_value
            current_job_path.mkdir()
            (current_job_path/'request.json').write_text(json.dumps({'building_design_ko':'나무 집','translated_design':'A wooden house.'},ensure_ascii=False))
            current_manager_value=FluxImageGenerationManager('flux-building')
            current_manager_value.job_storage_root=current_job_root
            with patch.object(ImageGenerationManager,'list_generation_history',return_value=[{'id':current_identifier_value,'request':{'building_design_ko':'나무 집'}}]):
                current_history_value=current_manager_value.list_generation_history()
            self.assertEqual(current_history_value[0]['request']['translated_design'],'A wooden house.')
