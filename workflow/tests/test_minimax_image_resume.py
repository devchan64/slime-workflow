"""MiniMax 이미지 재개: 입력 무결성·잠금·공용 명령 계약."""
import base64
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from generators.minimax_h3_image.contracts import validate_request
from workflow.domains.image.three_reference_generation import save_three_reference_inputs
from workflow.domains.minimax_h3_image.generation import MiniMaxH3ImageManager
from workflow.common.management_gateway import MANAGEMENT_SERVICE_COMMANDS


class MiniMaxImageResumeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.manager = MiniMaxH3ImageManager()
        self.manager.job_storage_root = Path(self.temp.name)
        self.job = self.manager.job_storage_root/'2026-12-03_07-27-28-bb0dc83f'
        self.job.mkdir()
        buffer = io.BytesIO(); Image.new('RGB',(16,16),'white').save(buffer,format='PNG')
        self.request = validate_request({'action':'generate','prompt':'female mannequin','images':[base64.b64encode(buffer.getvalue()).decode()],'width':1536,'height':1536,'steps':6,'seed':42})
        saved = save_three_reference_inputs(self.job,self.request)
        (self.job/'request.json').write_text(json.dumps(saved))
        (self.job/'status.json').write_text(json.dumps({'status':'failed','error':'old error'}))
        (self.job/'gpu-command.json').write_text(json.dumps({'command':self.manager._resume_command(self.job),'service':'minimax-h3-image'}))
        (self.job/'worker.log').write_text('old log\n')
        self.runtime = patch.object(self.manager,'validate_generation_runtime')
        self.runtime.start(); self.addCleanup(self.runtime.stop)

    def test_preview_and_reviewed_resume_preserve_input_and_log(self):
        self.assertTrue({'logs','resume-preview','resume-reviewed'} <= set(MANAGEMENT_SERVICE_COMMANDS['minimax-h3-image']))
        original=(self.job/'request.json').read_bytes()
        preview=self.manager.preview_generation_resume(self.job)
        self.assertEqual((preview['id'],preview['status'],preview['service']),(self.job.name,'failed','minimax-h3-image'))
        with patch('workflow.common.gpu_job_queue.launch_gpu_process') as launch:
            result=self.manager.resume_reviewed_generation_job(self.job,preview['expected_resume_fingerprint'])
        self.assertEqual(result,{'id':self.job.name,'status':'queued'})
        self.assertEqual((self.job/'request.json').read_bytes(),original)
        self.assertEqual((self.job/'worker.log').read_text(),'old log\n')
        launch.assert_called_once()
        with self.assertRaises(ValueError): self.manager.resume_reviewed_generation_job(self.job,preview['expected_resume_fingerprint'])

    def test_input_and_reference_mutation_rejected(self):
        preview=self.manager.preview_generation_resume(self.job)
        (self.job/'reference-1.png').write_bytes(b'changed')
        with patch('workflow.common.gpu_job_queue.launch_gpu_process') as launch:
            with self.assertRaises(ValueError): self.manager.resume_reviewed_generation_job(self.job,preview['expected_resume_fingerprint'])
            launch.assert_not_called()
        self.assertEqual(json.loads((self.job/'status.json').read_text())['status'],'failed')

    def test_changed_status_or_command_rejected(self):
        for name,value in [('status.json',{'status':'completed'}),('gpu-command.json',{'command':['false'],'service':'minimax-h3-image'})]:
            with self.subTest(name=name):
                preview=self.manager.preview_generation_resume(self.job)
                path=self.job/name; previous=path.read_bytes();path.write_text(json.dumps(value))
                with patch('workflow.common.gpu_job_queue.launch_gpu_process') as launch:
                    with self.assertRaises(ValueError):self.manager.resume_reviewed_generation_job(self.job,preview['expected_resume_fingerprint'])
                    launch.assert_not_called()
                path.write_bytes(previous)

    def test_invalid_target_or_active_job_rejected(self):
        (self.job/'status.json').write_text('{"status":"running"}')
        with self.assertRaises(ValueError): self.manager.preview_generation_resume(self.job)
        with self.assertRaises(ValueError): self.manager.preview_generation_resume(self.job.parent/'../outside')

    def test_existing_results_are_not_overwritten(self):
        preview = self.manager.preview_generation_resume(self.job)
        result = self.job/'result.png'
        result.write_bytes(b'previous result')
        with patch('workflow.common.gpu_job_queue.launch_gpu_process') as launch:
            with self.assertRaisesRegex(ValueError, '기존 결과 파일'):
                self.manager.resume_reviewed_generation_job(self.job, preview['expected_resume_fingerprint'])
            launch.assert_not_called()
        self.assertEqual(result.read_bytes(), b'previous result')
        self.assertEqual(json.loads((self.job/'status.json').read_text())['status'], 'failed')

    def test_duplicate_requires_current_review_and_allows_intentional_repeat(self):
        import shutil
        previous_review_record = self.manager.preview_generation_resume(self.job)
        duplicate_job_path = self.job.parent/'2026-12-04_07-27-28-bb0dc83f'
        shutil.copytree(self.job, duplicate_job_path)
        with patch('workflow.common.gpu_job_queue.launch_gpu_process') as launch:
            for current_job_state in ('queued', 'running', 'completed'):
                (duplicate_job_path/'status.json').write_text(json.dumps({'status': current_job_state}))
                with self.assertRaisesRegex(ValueError, '동일 입력'):
                    self.manager.resume_reviewed_generation_job(self.job, previous_review_record['expected_resume_fingerprint'])
                previous_review_record = self.manager.preview_generation_resume(self.job)
                self.assertIn(duplicate_job_path.name, previous_review_record['duplicate_warning'])
            launch.assert_not_called()
            with self.assertRaisesRegex(ValueError, '동일 입력'):
                self.manager.validate_generation_resume(self.job)
            self.manager.resume_reviewed_generation_job(self.job, previous_review_record['expected_resume_fingerprint'])
            launch.assert_called_once()

    def test_changed_seed_or_reference_is_distinct(self):
        import shutil
        duplicate_job_path = self.job.parent/'2026-12-04_07-27-28-bb0dc83f'
        shutil.copytree(self.job, duplicate_job_path)
        (duplicate_job_path/'status.json').write_text('{"status":"queued"}')
        saved_image_request = json.loads((self.job/'request.json').read_text())
        for changed_input_record in ({**saved_image_request, 'seed': 43}, {**saved_image_request, 'references': [], 'reference_snapshots': []}):
            (duplicate_job_path/'request.json').write_text(json.dumps(changed_input_record))
            self.assertNotIn('duplicate_warning', self.manager.preview_generation_resume(self.job))
