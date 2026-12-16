import base64
import io
import json
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from workflow.common.management_gateway import resolve_management_command
from workflow.domains.image.three_reference_generation import save_three_reference_inputs
from workflow.domains.minimax_h3.generation import MiniMaxH3GenerationManager


class MiniMaxResumeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.manager = MiniMaxH3GenerationManager()
        self.manager.job_storage_root = Path(self.temp.name)
        self.job = self.manager.job_storage_root / '2026-12-16_16-55-02-5a46e88e'
        self.job.mkdir()
        image = io.BytesIO()
        Image.new('RGB', (32, 32), 'white').save(image, format='PNG')
        encoded = base64.b64encode(image.getvalue()).decode()
        saved = save_three_reference_inputs(self.job, {'images': [encoded, encoded], 'mode': 'first_last', 'seed': 42})
        (self.job / 'request.json').write_text(json.dumps(saved))
        (self.job / 'status.json').write_text('{"status":"failed"}')
        self.manager.current_assets_validator = lambda: None
        for current_patch in (patch.object(self.manager, 'validate_generation_runtime'),
                              patch.object(self.manager, 'inspect_video_resume_availability', return_value='available'),
                              patch('workflow.common.reference_video_generation.recover_interrupted_video_job')):
            current_patch.start()
            self.addCleanup(current_patch.stop)

    def test_routes_and_reviewed_resume(self):
        for operation in ('resume-preview', 'resume-reviewed'):
            payload = {'id': self.job.name}
            if operation == 'resume-reviewed':
                payload['expected_resume_fingerprint'] = 'a' * 64
            self.assertIsNotNone(resolve_management_command('minimax-h3-i2v', operation, payload))
        preview = self.manager.preview_generation_resume(self.job)
        def submit(path, **kwargs):
            kwargs['resume_locked_preflight_callback'](path)
            return {'id': path.name, 'status': 'queued'}
        with patch('workflow.common.model_prepare_process.hold_registered_preparation_guard', return_value=nullcontext()), patch('workflow.common.gpu_job_queue.resume_gpu_generation', side_effect=submit) as enqueue:
            result = self.manager.resume_reviewed_generation_job(self.job, preview['expected_resume_fingerprint'])
            self.assertEqual(result['status'], 'queued')
            self.assertEqual(enqueue.call_args.kwargs['expected_resume_service'], 'minimax-h3-i2v')
            (self.job / 'reference-2.png').write_bytes(b'changed')
            with self.assertRaises(ValueError):
                self.manager.resume_reviewed_generation_job(self.job, preview['expected_resume_fingerprint'])

    def test_rejects_active_job_and_inconsistent_inputs(self):
        (self.job / 'status.json').write_text('{"status":"queued"}')
        with self.assertRaises(ValueError):
            self.manager.preview_generation_resume(self.job)
        (self.job / 'status.json').write_text('{"status":"failed"}')
        request_path = self.job / 'request.json'
        request = json.loads(request_path.read_text())
        request['mode'] = 'first'
        request_path.write_text(json.dumps(request))
        with self.assertRaises(ValueError):
            self.manager.preview_generation_resume(self.job)


if __name__ == '__main__':
    unittest.main()
