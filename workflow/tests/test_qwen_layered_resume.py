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
from workflow.generators.qwen_image_layered.service import LayeredManager, validate_request


class LayeredResumeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.manager=LayeredManager(); self.manager.job_storage_root=Path(self.temp.name)
        self.job=self.manager.job_storage_root/'2026-12-15_14-22-43-fe93fc15'; self.job.mkdir()
        buf=io.BytesIO(); Image.new('RGB',(32,48),'white').save(buf,format='PNG')
        request=validate_request({'action':'generate','images':[base64.b64encode(buf.getvalue()).decode()],'prompt':'character','layers':4,'seed':42,'steps':10})
        saved=save_three_reference_inputs(self.job,request)
        (self.job/'request.json').write_text(json.dumps(saved))
        (self.job/'status.json').write_text(json.dumps({'status':'failed'}))
        self.manager.current_assets_validator=lambda:None
        self.patches=[patch.object(self.manager,'inspect_video_resume_availability',return_value='available'),patch('workflow.common.reference_video_generation.recover_interrupted_video_job')]
        for p in self.patches:p.start();self.addCleanup(p.stop)

    def test_preview_routes_and_input_integrity(self):
        for operation in ('resume-preview','resume-reviewed'):
            payload={'id':self.job.name}
            if operation=='resume-reviewed':payload['expected_resume_fingerprint']='a'*64
            self.assertIsNotNone(resolve_management_command('qwen-image-layered',operation,payload))
        result=self.manager.preview_generation_resume(self.job)
        self.assertEqual((result['service'],result['status']),('qwen-image-layered','failed'))
        self.assertEqual(len(result['expected_resume_fingerprint']),64)
        (self.job/'reference-1.png').write_bytes(b'changed')
        with self.assertRaises(ValueError):self.manager.preview_generation_resume(self.job)

    def test_queued_and_retired_settings_cannot_resume(self):
        (self.job/'status.json').write_text('{"status":"queued"}')
        with self.assertRaises(ValueError):self.manager.preview_generation_resume(self.job)
        (self.job/'status.json').write_text('{"status":"failed"}')
        p=self.job/'request.json';d=json.loads(p.read_text());d['steps']=20;p.write_text(json.dumps(d))
        with self.assertRaises(ValueError):self.manager.preview_generation_resume(self.job)

    def test_reviewed_resume_revalidates_and_submits(self):
        preview=self.manager.preview_generation_resume(self.job)
        def submit(path, **kwargs):
            kwargs['resume_locked_preflight_callback'](path)
            return {'id':path.name,'status':'queued'}
        with patch('workflow.common.model_prepare_process.hold_registered_preparation_guard',return_value=nullcontext()), patch('workflow.common.gpu_job_queue.resume_gpu_generation',side_effect=submit) as enqueue:
            result=self.manager.resume_reviewed_generation_job(self.job,preview['expected_resume_fingerprint'])
            self.assertEqual(result['status'],'queued')
            self.assertEqual(enqueue.call_args.kwargs['expected_resume_service'],'qwen-image-layered')
            (self.job/'reference-1.png').write_bytes(b'changed')
            with self.assertRaises(ValueError):self.manager.resume_reviewed_generation_job(self.job,preview['expected_resume_fingerprint'])

if __name__=='__main__': unittest.main()
