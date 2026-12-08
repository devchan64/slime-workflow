"""FLUX 마네킨 폐기: 서비스 생성 경계와 읽기 경로 보존."""
import unittest
import io
import json
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch
from workflow.domains.image.flux_image_generation import FluxImageGenerationManager

class FluxMannequinRetirementTests(unittest.TestCase):
    def test_new_and_all_resume_paths_rejected_before_io(self):
        manager=FluxImageGenerationManager('flux-mannequin')
        calls=(lambda:manager.validate_generation_request({}),lambda:manager.validate_generation_resume_target(Path('/missing')),lambda:manager.validate_generation_resume(Path('/missing')),lambda:manager.resume_generation_job(Path('/missing'),{},None),lambda:manager.resume_reviewed_untranslated_generation(Path('/missing'),{},'x'),lambda:manager.preview_generation_resume(Path('/missing')),lambda:manager.resume_reviewed_generation_job(Path('/missing'),'x'),lambda:manager.resume_reviewed_generation_guarded(Path('/missing'),'x'))
        for call in calls:
            with self.subTest(call=call),self.assertRaisesRegex(ValueError,'폐기'):
                call()
    def test_all_flux_profiles_reject_generation(self):
        from workflow.domains.image.flux_profiles import FLUX_IMAGE_PROFILE_RECORDS
        from workflow.domains.image.flux_expression_generation import FluxExpressionGenerationManager
        managers = [FluxImageGenerationManager(name) for name in FLUX_IMAGE_PROFILE_RECORDS]
        for manager in [*managers, FluxExpressionGenerationManager()]:
            with self.subTest(manager=manager.route_prefix_value), self.assertRaisesRegex(ValueError, '폐기'):
                manager.validate_generation_request({})

    def test_history_paths_preserved(self):
        manager=FluxImageGenerationManager('flux-mannequin')
        self.assertEqual(manager.job_storage_root.name,'flux-mannequin-generator')
        self.assertEqual(manager.history_storage_path().name,'flux-mannequin')

    def test_gateway_generation_and_resume_are_rejected_without_starting_jobs(self):
        from workflow.common.management_gateway import ManagementCommandGateway
        manager=FluxImageGenerationManager('flux-mannequin')
        for command,payload in [('generate',{'action':'generate','prompt':'test','images':[],'width':768,'height':768,'steps':16,'seed':42}),('resume',{'id':'2026-11-16_18-54-36-99fdda24'}),('resume-preview',{'id':'2026-11-16_18-54-36-99fdda24'}),('resume-reviewed',{'id':'2026-11-16_18-54-36-99fdda24','expected_resume_fingerprint':'0'*64})]:
            body=json.dumps({'service':'flux-mannequin','command':command,'payload':payload}).encode()
            handler=SimpleNamespace(path='/management/command',command='POST',headers={'Host':'127.0.0.1:8770','Origin':'http://127.0.0.1:8770','Content-Type':'application/json','Content-Length':str(len(body))},server=SimpleNamespace(server_port=8770),rfile=io.BytesIO(body),wfile=io.BytesIO(),responses=[])
            handler.send_response=handler.responses.append;handler.send_header=lambda *args:None;handler.end_headers=lambda:None
            with self.subTest(command=command),patch.object(manager,'launch_generation_worker',side_effect=AssertionError('unexpected launch')):
                ManagementCommandGateway({'flux-mannequin':manager.handle_image_request}).handle(handler)
                self.assertEqual(handler.responses,[400]);self.assertIn('폐기',handler.wfile.getvalue().decode())
